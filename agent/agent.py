#!/usr/bin/env python3
"""Агент: Claude через API приймає рішення по подіях ринку Binance Futures і пояснює їх.

РЕЖИМ ЛИШЕ ПАПЕРОВИЙ: ордерів на біржу агент не ставить і ключів біржі не використовує. Він читає публічні дані,
журнал сигналів бота та ліквідації з записувача, викликає модель і веде паперові позиції за хвилинними свічками.
Жорсткі межі (стоп, тейк, час, кількість позицій, денна кількість викликів) зашиті в код — модель їх змінити не може.

Середовище (/etc/altbot.env): CLAUDE_KEY (обов'язково), AGENT_MODEL, AGENT_MAX_CALLS_DAY, AGENT_USD, TG_TOKEN, TG_CHAT, BOT_STATE_DIR.
Запуск: python3 agent.py  |  перевірка ключа: python3 agent.py check
"""
import json, os, re, sys, time, urllib.error, urllib.parse, urllib.request

E = os.environ.get
SDIR = E("BOT_STATE_DIR", "/var/lib/altbot")
KEY = E("CLAUDE_KEY", "")
MODEL = E("AGENT_MODEL", "claude-sonnet-5-5")
API_VER = E("AGENT_API_VERSION", "2026-10-21")
MAX_CALLS = int(E("AGENT_MAX_CALLS_DAY", "150"))
USD = float(E("AGENT_USD", "1000"))              # умовний розмір паперової угоди, щоб показувати результат у доларах
MAX_OPEN, COST, STOP_SLIP = 3, 0.0025, 0.003     # витрати на угоду (комісії + прослизання) і додаткове прослизання на стопі
STOP_RANGE, TP_RANGE, HOLD_RANGE = (2.0, 12.0), (2.0, 40.0), (5, 4320)
FAPI = "https://fapi.binance.com"
API = "https://api.anthropic.com"
STATE = os.path.join(SDIR, "agent_state.json"); JOURNAL = os.path.join(SDIR, "agent.jsonl")
SIGNALS = os.path.join(SDIR, "signals.jsonl"); LIQDIR = E("COLLECT_DIR", os.path.join(SDIR, "data"))
HERE = os.path.dirname(os.path.abspath(__file__)); PLAYBOOK = os.path.join(HERE, "PLAYBOOK.md")
UA = {"User-Agent": "Mozilla/5.0 (altagent)"}
now = lambda: int(time.time() * 1000)

SYSTEM = """Ти — обережний трейдер ф'ючерсів Binance (USDT-перпетуали), який приймає рішення по одній монеті за раз.
Це паперова торгівля для перевірки, чи твої рішення кращі за прості правила. Кожне рішення потім порівнюють із результатом.

Як працювати:
- Тебе будять на подію (сигнал бота, обвал чи памп монети, оголошення біржі, перевірка відкритої позиції). Ти бачиш досьє монети.
- Типова правильна відповідь — skip. Входь лише коли кілька незалежних ознак показують в один бік і ти можеш назвати, хто саме буде змушений продавати (для шорта) чи купувати (для лонга).
- Якщо картина цікава, але момент ще не той — skip із recheck_min (3–60): тебе розбудять знову з новими даними. Не більше трьох разів на подію.
- Для входу обов'язково вкажи stop_pct, tp_pct і max_hold_min. Стоп ставиться завжди; розмір позиції фіксований і від тебе не залежить.
- Для відкритої позиції відповідай hold або close (можна уточнити stop_pct, tp_pct).
- confidence: твоя чесна оцінка ймовірності, що угода закриється в плюс після витрат 0.25%. Якщо нижче 0.55 — це skip.
- reason: 2–3 речення українською, конкретно: що саме в даних вирішило. Без загальних фраз.
- Не вигадуй даних, яких немає в досьє. Якщо даних бракує — це аргумент за skip.
Нижче пам'ятка з перевірених фактів про цей ринок. Вона важливіша за загальні уявлення про трейдинг.

"""

TOOL = {"name": "decide", "description": "Рішення по події для однієї монети",
        "input_schema": {"type": "object", "properties": {
            "action": {"type": "string", "enum": ["short", "long", "skip", "hold", "close"]},
            "stop_pct": {"type": "number", "description": "стоп у % від ціни входу"},
            "tp_pct": {"type": "number", "description": "тейк у % від ціни входу"},
            "max_hold_min": {"type": "integer", "description": "скільки хвилин тримати щонайбільше"},
            "confidence": {"type": "number", "description": "0..1"},
            "recheck_min": {"type": "integer", "description": "0 або 3..60: розбудити знову через стільки хвилин"},
            "reason": {"type": "string"}},
            "required": ["action", "confidence", "reason"]}}


def log(*a):
    print(time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()), *a, flush=True)


def http_json(url, params=None, headers=None, body=None, timeout=20):
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers=dict(UA, **(headers or {})), data=json.dumps(body).encode() if body is not None else None)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def pub(path, **p):
    return http_json(FAPI + path, p)


def tg(text):
    tok, chat = E("TG_TOKEN"), E("TG_CHAT")
    log("TG:", text.replace("\n", " | ")[:300])
    if not tok or not chat:
        return
    try:
        urllib.request.urlopen(urllib.request.Request("https://api.telegram.org/bot%s/sendMessage" % tok,
                               data=urllib.parse.urlencode({"chat_id": chat, "text": text[:3900]}).encode()), timeout=10)
    except Exception:  # noqa: BLE001
        pass


def journal(rec):
    with open(JOURNAL, "a") as f:
        f.write(json.dumps(dict(rec, t=rec.get("t") or now()), ensure_ascii=False) + "\n")


def load_state():
    try:
        st = json.load(open(STATE))
    except Exception:  # noqa: BLE001
        st = {}
    for k, v in (("pos", []), ("seen", {}), ("wake", []), ("calls", {}), ("sig_t", now()), ("news_ids", []), ("news", []), ("closed_at", {}), ("tg_day", {})):
        st.setdefault(k, v)
    return st


def save_state(st):
    tmp = STATE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(st, f, ensure_ascii=False)
    os.replace(tmp, STATE)


# ---------------------------------------------------------------- модель
def ask(dossier, playbook, model=None, version=None):
    """Один виклик моделі. Повертає (рішення dict, usage dict). Кидає виняток, якщо відповіді немає."""
    body = {"model": model or MODEL, "max_tokens": 700,
            "system": [{"type": "text", "text": SYSTEM + playbook, "cache_control": {"type": "ephemeral"}}],
            "tools": [TOOL], "tool_choice": {"type": "tool", "name": "decide"},
            "messages": [{"role": "user", "content": dossier}]}
    hdr = {"x-api-key": KEY, "anthropic-version": version or API_VER, "content-type": "application/json"}
    try:
        d = http_json(API + "/v1/messages", headers=hdr, body=body, timeout=90)
    except urllib.error.HTTPError as e:
        msg = e.read()[:400].decode("utf-8", "replace")
        if e.code == 400 and "version" in msg.lower() and (version or API_VER) != "2023-06-01":
            return ask(dossier, playbook, model, "2023-06-01")
        raise RuntimeError("API %d: %s" % (e.code, msg))
    for blk in d.get("content", []):
        if blk.get("type") == "tool_use" and isinstance(blk.get("input"), dict):
            return blk["input"], d.get("usage", {})
    txt = " ".join(b.get("text", "") for b in d.get("content", []) if b.get("type") == "text")
    m = re.search(r"\{.*\}", txt, re.S)
    if m:
        return json.loads(m.group(0)), d.get("usage", {})
    raise RuntimeError("модель не повернула рішення")


def clamp(x, lo, hi, default):
    try:
        return max(lo, min(hi, float(x)))
    except (TypeError, ValueError):
        return default


def normalize(dec, has_pos):
    """Межі, які модель не може обійти."""
    a = str(dec.get("action", "skip")).lower()
    conf = clamp(dec.get("confidence"), 0.0, 1.0, 0.0)
    if has_pos:
        a = a if a in ("hold", "close") else "hold"
    else:
        a = a if a in ("short", "long", "skip") else "skip"
        if a in ("short", "long") and (conf < 0.55 or dec.get("stop_pct") is None or dec.get("tp_pct") is None):
            a = "skip"
    out = {"action": a, "confidence": round(conf, 2), "reason": str(dec.get("reason", ""))[:600],
           "recheck_min": int(clamp(dec.get("recheck_min"), 0, 60, 0))}
    if out["recheck_min"] and out["recheck_min"] < 3:
        out["recheck_min"] = 3
    if a in ("short", "long") or (has_pos and dec.get("stop_pct") is not None):
        out["stop_pct"] = clamp(dec.get("stop_pct"), *STOP_RANGE, default=6.0)
    if a in ("short", "long") or (has_pos and dec.get("tp_pct") is not None):
        out["tp_pct"] = clamp(dec.get("tp_pct"), *TP_RANGE, default=8.0)
    if a in ("short", "long"):
        out["max_hold_min"] = int(clamp(dec.get("max_hold_min"), *HOLD_RANGE, default=60))
    return out


# ---------------------------------------------------------------- досьє
_INFO = {"t": 0, "d": {}}


def info():
    if time.time() - _INFO["t"] > 3600:
        try:
            ex = pub("/fapi/v1/exchangeInfo")
            _INFO["d"] = {s["symbol"]: s for s in ex["symbols"] if s.get("contractType") == "PERPETUAL" and s.get("quoteAsset") == "USDT"}
            _INFO["t"] = time.time()
        except Exception as e:  # noqa: BLE001
            log("exchangeInfo:", type(e).__name__)
    return _INFO["d"]


def liq_sums(sym, minutes):
    """Ліквідації з файлу записувача: (лонгів $, шортів $) за останні хвилини. None, якщо файлу немає."""
    fn = os.path.join(LIQDIR, "liq-%s.csv" % time.strftime("%Y-%m-%d", time.gmtime()))
    try:
        with open(fn, "rb") as f:
            f.seek(0, 2); size = f.tell(); f.seek(max(0, size - 400_000)); tail = f.read().decode("utf-8", "replace").splitlines()[1:]
    except Exception:  # noqa: BLE001
        return None
    lo = now() - minutes * 60_000; L = S = 0.0
    for line in tail:
        p = line.split(",")
        if len(p) < 6 or p[1] != sym:
            continue
        try:
            if int(float(p[0])) >= lo:
                if p[2] == "SELL":
                    L += float(p[5])
                else:
                    S += float(p[5])
        except ValueError:
            pass
    return L, S


def fmt(x, n=4):
    return ("%." + str(n) + "g") % x


def hm(ms):
    return time.strftime("%H:%M", time.gmtime(ms / 1000))


def dossier(sym, event, st, pos=None):
    """Текст для моделі + короткі ознаки для журналу. Усі дані публічні."""
    k1 = pub("/fapi/v1/klines", symbol=sym, interval="1m", limit=46)
    k5 = pub("/fapi/v1/klines", symbol=sym, interval="5m", limit=37)
    kh = pub("/fapi/v1/klines", symbol=sym, interval="1h", limit=49)
    tk = pub("/fapi/v1/ticker/24hr", symbol=sym); px = float(tk["lastPrice"])
    def ratio(path, key, n):
        try:
            return [float(x[key]) for x in pub(path, symbol=sym, period="5m", limit=n)]
        except Exception:  # noqa: BLE001
            return []
    oi = ratio("/futures/data/openInterestHist", "sumOpenInterestValue", 24)
    crowd = ratio("/futures/data/globalLongShortAccountRatio", "longShortRatio", 24)
    top = ratio("/futures/data/topLongShortPositionRatio", "longShortRatio", 24)
    taker = ratio("/futures/data/takerlongshortRatio", "buySellRatio", 12)
    try:
        prem = pub("/fapi/v1/premiumIndex", symbol=sym); fh = pub("/fapi/v1/fundingRate", symbol=sym, limit=6)
    except Exception:  # noqa: BLE001
        prem, fh = {}, []
    try:
        d = pub("/fapi/v1/depth", symbol=sym, limit=500)
        bb = [(float(p), float(q)) for p, q in d["bids"]]; aa = [(float(p), float(q)) for p, q in d["asks"]]; mid = (bb[0][0] + aa[0][0]) / 2
        book = {pc: (sum(p * q for p, q in aa if p / mid - 1 <= pc), sum(p * q for p, q in bb if 1 - p / mid <= pc)) for pc in (0.01, 0.02, 0.05)}
    except Exception:  # noqa: BLE001
        book = {}
    try:
        bh = pub("/fapi/v1/klines", symbol="BTCUSDT", interval="1h", limit=25); b1 = float(bh[-1][4]) / float(bh[-2][4]) - 1; b24 = float(bh[-1][4]) / float(bh[0][4]) - 1
    except Exception:  # noqa: BLE001
        b1 = b24 = float("nan")
    inf = info().get(sym, {}); ob = int(inf.get("onboardDate") or 0); dd = int(inf.get("deliveryDate") or 0)
    age = (now() - ob) / 86400_000 if ob else None
    delist = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(dd / 1000)) if dd and dd < now() + 365 * 86400_000 else None
    c1 = [float(x[4]) for x in k1]; ch = [float(x[4]) for x in kh]
    hi240 = max(float(x[2]) for x in k5[-48:]) if k5 else px
    feat = {"px": px, "chg24": float(tk["priceChangePercent"]), "qv": round(float(tk["quoteVolume"])),
            "r5": round(px / c1[-6] - 1, 4) if len(c1) > 6 else None, "r30": round(px / c1[-31] - 1, 4) if len(c1) > 31 else None,
            "r60": round(px / ch[-2] - 1, 4) if len(ch) > 2 else None, "hi_3h": round(px / hi240 - 1, 4),
            "oi_usd": round(oi[-1]) if oi else None, "oi30": round(oi[-1] / oi[-7] - 1, 4) if len(oi) > 7 else None,
            "crowd": crowd[-1] if crowd else None, "crowd30": round(crowd[-1] / crowd[-7] - 1, 4) if len(crowd) > 7 else None,
            "top": top[-1] if top else None, "top30": round(top[-1] / top[-7] - 1, 4) if len(top) > 7 else None,
            "f": round(float(prem.get("lastFundingRate", 0)) * 100, 4) if prem else None, "age": round(age, 1) if age else None, "delist": bool(delist)}
    L = ["ПОДІЯ: " + event, "",
         "МОНЕТА %s | ціна %s | за 24 год %+.1f%% (макс %s, мін %s) | обсяг за добу $%.1f млн | на ф'ючерсах %s | делістинг: %s" % (
             sym, fmt(px, 6), feat["chg24"], tk["highPrice"], tk["lowPrice"], feat["qv"] / 1e6,
             ("%.0f дн." % age) if age else "невідомо", delist or "ні")]
    if prem:
        nxt = (int(prem.get("nextFundingTime", 0)) - now()) / 60000
        L.append("ФАНДИНГ: зараз %+.4f%% (виплата через %.0f хв); останні виплати: %s" % (feat["f"], nxt, " ".join("%+.3f" % (float(x["fundingRate"]) * 100) for x in fh)))
    if oi:
        L.append("OI, $ млн (кожні 5 хв, старі→нові): " + " ".join("%.2f" % (x / 1e6) for x in oi))
    if crowd:
        L.append("НАТОВП лонг/шорт за акаунтами (5 хв): " + " ".join("%.2f" % x for x in crowd))
    if top:
        L.append("ТОП-ТРЕЙДЕРИ лонг/шорт за позиціями (5 хв): " + " ".join("%.2f" % x for x in top))
    if taker:
        L.append("ТЕЙКЕРИ купівля/продаж (5 хв): " + " ".join("%.2f" % x for x in taker))
    if book:
        L.append("СТАКАН, $ тис. (продаж / купівля): " + "; ".join("у межах %d%%: %.0f / %.0f" % (pc * 100, a / 1e3, b / 1e3) for pc, (a, b) in book.items()))
    for mins in (60, 10):
        ls = liq_sums(sym, mins)
        if ls is not None:
            L.append("ЛІКВІДАЦІЇ за %d хв: лонгів $%.0f тис., шортів $%.0f тис." % (mins, ls[0] / 1e3, ls[1] / 1e3))
    L.append("BTC: за годину %+.2f%%, за 24 год %+.2f%%" % (b1 * 100, b24 * 100))
    L.append("СВІЧКИ 1 год (час UTC, закриття, зміна %, обсяг $ млн), старі→нові:")
    L.append(" | ".join("%s %s %+.1f %.1f" % (hm(int(x[0])), fmt(float(x[4]), 5), (float(x[4]) / float(x[1]) - 1) * 100, float(x[7]) / 1e6) for x in kh[-36:]))
    L.append("СВІЧКИ 5 хв (час, відкр, макс, мін, закр, обсяг $ тис.):")
    L.append(" | ".join("%s %s %s %s %s %.0f" % (hm(int(x[0])), fmt(float(x[1]), 5), fmt(float(x[2]), 5), fmt(float(x[3]), 5), fmt(float(x[4]), 5), float(x[7]) / 1e3) for x in k5[-30:]))
    L.append("СВІЧКИ 1 хв (час, макс, мін, закр, обсяг $ тис.):")
    L.append(" | ".join("%s %s %s %s %.0f" % (hm(int(x[0])), fmt(float(x[2]), 5), fmt(float(x[3]), 5), fmt(float(x[4]), 5), float(x[7]) / 1e3) for x in k1[-40:]))
    base = sym[:-4]
    news = [n["title"] for n in st.get("news", []) if re.search(r"\b%s\b" % re.escape(base), n["title"].upper())][-5:]
    L.append("ОГОЛОШЕННЯ Binance про цю монету: " + ("; ".join(news) if news else "немає серед останніх"))
    hist = recent(sym, 5)
    if hist:
        L.append("ТВОЇ МИНУЛІ РІШЕННЯ по цій монеті: " + " || ".join(hist))
    L.append("ТВОЯ СТАТИСТИКА: " + stats_line())
    if pos:
        pnl = pos["side"] * (px / pos["entry"] - 1) * 100
        L.append("ВІДКРИТА ПАПЕРОВА ПОЗИЦІЯ: %s з %s, зараз %+.2f%%, стоп %.1f%%, тейк %.1f%%, минуло %d хв із %d. Чому відкривав: %s" % (
            "шорт" if pos["side"] < 0 else "лонг", fmt(pos["entry"], 6), pnl, pos["stop_pct"], pos["tp_pct"], (now() - pos["t_open"]) / 60000, pos["hold_min"], pos.get("reason", "")[:200]))
    else:
        L.append("Відкритих паперових позицій зараз: %d з %d можливих." % (len(st["pos"]), MAX_OPEN))
    return "\n".join(L), feat, px


def rows(n=3000):
    try:
        return [json.loads(x) for x in open(JOURNAL).readlines()[-n:] if x.strip()]
    except Exception:  # noqa: BLE001
        return []


def recent(sym, n):
    out = []
    for r in rows(1500):
        if r.get("s") != sym:
            continue
        if r.get("type") == "decision":
            out.append("%s %s (впевн. %.2f)" % (time.strftime("%d.%m %H:%M", time.gmtime(r["t"] / 1000)), r["action"], r.get("confidence", 0)))
        elif r.get("type") == "close":
            out.append("%s закрито %+.2f%% (%s)" % (time.strftime("%d.%m %H:%M", time.gmtime(r["t"] / 1000)), r["pnl_pct"], r["why"]))
    return out[-n:]


def stats_line():
    cl = [r for r in rows() if r.get("type") == "close"][-30:]
    if not cl:
        return "закритих угод ще немає."
    p = [r["pnl_pct"] for r in cl]
    return "останні %d закритих: у плюсі %d, середній результат %+.2f%%, сума %+.1f%%." % (len(p), sum(1 for x in p if x > 0), sum(p) / len(p), sum(p))


# ---------------------------------------------------------------- події
def ev_signals(st):
    out = []
    try:
        lines = open(SIGNALS).readlines()[-200:]
    except Exception:  # noqa: BLE001
        return out
    for x in lines:
        try:
            r = json.loads(x)
        except ValueError:
            continue
        if r.get("t", 0) <= st["sig_t"]:
            continue
        st["sig_t"] = r["t"]
        note = "сигнал бота %s (фандинг %s%%, OI за добу %s, OI $%s). Бот: %s" % (
            "+".join(r.get("tags") or []), r.get("f"), r.get("oi24"), r.get("oiusd"), "поставив лімітку на шорт" if r.get("taken") else "пропустив (%s)" % r.get("skip"))
        out.append({"kind": "signal", "s": r["s"], "note": note})
    return out


def ev_movers(st, tick=None):
    """Монети з різким рухом: обвал від максимуму доби або памп."""
    out = []
    try:
        tick = tick if tick is not None else pub("/fapi/v1/ticker/24hr")
    except Exception:  # noqa: BLE001
        return out
    known = info(); cand = []
    for x in tick:
        s = x["symbol"]
        if s not in known or known[s].get("status") != "TRADING":
            continue
        try:
            last, hi, lo, qv, chg = float(x["lastPrice"]), float(x["highPrice"]), float(x["lowPrice"]), float(x["quoteVolume"]), float(x["priceChangePercent"])
        except (KeyError, ValueError):
            continue
        if qv < 5e6 or lo <= 0 or hi <= 0:
            continue
        dd = last / hi - 1
        if dd <= -0.25 and hi / lo >= 1.4:
            cand.append((abs(dd), s, "обвал: %.0f%% від максимуму доби (за 24 год %+.0f%%)" % (dd * 100, chg)))
        elif chg >= 30:
            cand.append((chg / 100, s, "памп: за 24 год %+.0f%%, зараз %.0f%% від максимуму доби" % (chg, dd * 100)))
    for _, s, note in sorted(cand, reverse=True)[:4]:
        if now() - st["seen"].get("m:" + s, 0) > 90 * 60_000:
            st["seen"]["m:" + s] = now(); out.append({"kind": "mover", "s": s, "note": note})
    return out


def ev_news(st, fetch=None):
    """Оголошення Binance: делістинги (161) і нові лістинги (48). Якщо сторінка недоступна — тихо пропускаємо."""
    out = []
    for cat, label in ((161, "делістинг"), (48, "новий лістинг")):
        try:
            d = (fetch or http_json)("https://www.binance.com/bapi/composite/v1/public/cms/article/list/query",
                                     {"type": 1, "pageNo": 1, "pageSize": 10, "catalogId": cat}, timeout=15)
            arts = d["data"]["catalogs"][0]["articles"]
        except Exception:  # noqa: BLE001
            continue
        for a in arts:
            aid = str(a.get("id") or a.get("code")); title = str(a.get("title", ""))
            if aid in st["news_ids"]:
                continue
            st["news_ids"] = (st["news_ids"] + [aid])[-400:]
            st["news"] = (st["news"] + [{"t": int(a.get("releaseDate") or now()), "title": title, "cat": label}])[-60:]
            if not st.get("news_init"):
                continue                                              # перший запуск: лише запам'ятати, не реагувати на старе
            words = set(re.findall(r"[A-Z0-9]{2,12}", title.upper()))
            for s in info():
                if s[:-4] in words and now() - st["seen"].get("n:" + s, 0) > 6 * 3600_000:
                    st["seen"]["n:" + s] = now(); out.append({"kind": "news", "s": s, "note": "оголошення Binance (%s): %s" % (label, title[:200])})
    st["news_init"] = True
    return out


def ev_wake(st):
    due = [w for w in st["wake"] if w["t"] <= now()]
    st["wake"] = [w for w in st["wake"] if w["t"] > now()]
    return [{"kind": "recheck", "s": w["s"], "note": "повторна перевірка (%d з 3): %s" % (w["n"], w["note"]), "n": w["n"], "root": w["note"]} for w in due]


# ---------------------------------------------------------------- паперові позиції
def paper_step(p, candles, t_now):
    """Хвилинні свічки [(t, high, low, close)] → запис про закриття або None. Стоп перевіряється першим."""
    e, sd = p["entry"], p["side"]
    for t, h, l, c in candles:
        p["t_last"] = t + 59_999; p["last_px"] = c
        adverse = (h / e - 1) if sd < 0 else (1 - l / e); fav = (1 - l / e) if sd < 0 else (h / e - 1)
        if adverse * 100 >= p["stop_pct"]:
            return close_rec(p, -p["stop_pct"] / 100 - STOP_SLIP, "стоп", t)
        if fav * 100 >= p["tp_pct"]:
            return close_rec(p, p["tp_pct"] / 100, "тейк", t)
        if t - p["t_open"] >= p["hold_min"] * 60_000:
            return close_rec(p, sd * (c / e - 1), "час", t)
    return None


def close_rec(p, gross, why, t):
    return {"type": "close", "s": p["s"], "side": p["side"], "entry": p["entry"], "t_open": p["t_open"], "t": t, "pnl_pct": round((gross - COST) * 100, 2),
            "usd": round((gross - COST) * USD, 2), "why": why, "event": p.get("event"), "mins": round((t - p["t_open"]) / 60000)}


def day_pnl():
    d0 = int(time.time() // 86400) * 86400_000
    return sum(r["pnl_pct"] for r in rows() if r.get("type") == "close" and r["t"] >= d0)


def paper_tick(st):
    for p in list(st["pos"]):
        try:
            k = pub("/fapi/v1/klines", symbol=p["s"], interval="1m", startTime=p["t_last"] + 1, limit=120)
        except Exception:  # noqa: BLE001
            continue
        rec = paper_step(p, [(int(x[0]), float(x[2]), float(x[3]), float(x[4])) for x in k if int(x[6]) < now()], now())
        if rec:
            finish(st, p, rec)


def finish(st, p, rec):
    st["pos"].remove(p); st["closed_at"][p["s"]] = now(); journal(rec)
    tg("🧠 Агент (папір): %s закрито %+.2f%% (%s, %d хв). За добу %+.1f%%" % (p["s"], rec["pnl_pct"], rec["why"], rec["mins"], day_pnl()))


# ---------------------------------------------------------------- головний цикл
def calls_today(st):
    d = time.strftime("%Y-%m-%d", time.gmtime())
    st["calls"] = {d: st["calls"].get(d, 0)}
    return st["calls"][d]


def handle(st, ev, playbook):
    s = ev["s"]; pos = next((p for p in st["pos"] if p["s"] == s), None)
    if ev["kind"] != "position" and pos:
        return                                                         # по монеті вже є позиція — її веде окрема перевірка
    if calls_today(st) >= MAX_CALLS:
        log("денний ліміт викликів вичерпано"); return
    try:
        text, feat, px = dossier(s, ev["note"], st, pos)
        dec, usage = ask(text, playbook)
    except Exception as e:  # noqa: BLE001
        log("подія", s, "помилка:", type(e).__name__, str(e)[:200]); return
    st["calls"][time.strftime("%Y-%m-%d", time.gmtime())] += 1
    d = normalize(dec, bool(pos))
    if d["action"] in ("short", "long"):
        if len(st["pos"]) >= MAX_OPEN:
            d = dict(d, action="skip", reason="[немає вільних місць] " + d["reason"])
        elif now() - st["closed_at"].get(s, 0) < 30 * 60_000:
            d = dict(d, action="skip", reason="[перерва 30 хв після угоди] " + d["reason"])
        elif day_pnl() <= -15:
            d = dict(d, action="skip", reason="[денний ліміт втрат -15%] " + d["reason"])
    journal({"type": "decision", "s": s, "kind": ev["kind"], "event": ev["note"][:300], "px": px, "feat": feat, "model": MODEL,
             "tok": [usage.get("input_tokens"), usage.get("output_tokens"), usage.get("cache_read_input_tokens")], **d})
    log("рішення", s, ev["kind"], d["action"], d["confidence"], d["reason"][:160])
    if d["action"] in ("short", "long"):
        side = -1 if d["action"] == "short" else 1
        st["pos"].append({"s": s, "side": side, "entry": px, "t_open": now(), "t_last": now(), "t_check": now(), "stop_pct": d["stop_pct"], "tp_pct": d["tp_pct"],
                          "hold_min": d["max_hold_min"], "event": ev["note"][:200], "reason": d["reason"]})
        tg("🧠 Агент (папір): %s %s по %s | стоп %.1f%% | тейк %.1f%% | до %d хв | впевненість %.2f\nПодія: %s\nЧому: %s" % (
            "ШОРТ" if side < 0 else "ЛОНГ", s, fmt(px, 6), d["stop_pct"], d["tp_pct"], d["max_hold_min"], d["confidence"], ev["note"][:200], d["reason"]))
    elif pos and d["action"] == "close":
        rec = close_rec(pos, pos["side"] * (px / pos["entry"] - 1), "рішення агента", now())
        finish(st, pos, rec); log("закрито за рішенням:", d["reason"][:200])
    elif pos:
        pos["stop_pct"] = d.get("stop_pct", pos["stop_pct"]); pos["tp_pct"] = d.get("tp_pct", pos["tp_pct"])
    elif ev["kind"] == "signal":
        tg("🧠 Агент пропустив би %s: %s\n%s" % (s, ev["note"][:160], d["reason"]))
    if not pos and d["action"] == "skip" and d["recheck_min"] and ev.get("n", 0) < 3:
        st["wake"].append({"s": s, "t": now() + d["recheck_min"] * 60_000, "n": ev.get("n", 0) + 1, "note": ev.get("root") or ev["note"][:200]})


def main():
    if not KEY:
        raise SystemExit("Немає CLAUDE_KEY у середовищі")
    st = load_state(); mt = os.path.getmtime(__file__); t_mov = t_news = 0
    tg("🧠 Агент запущено (паперовий режим, модель %s). Викликів на добу до %d." % (MODEL, MAX_CALLS))
    while True:
        try:
            if os.path.getmtime(__file__) != mt:
                log("код оновлено — перезапуск"); save_state(st); sys.exit(0)
            playbook = open(PLAYBOOK).read() if os.path.exists(PLAYBOOK) else ""
            paper_tick(st)
            evs = ev_wake(st) + ev_signals(st)
            if time.time() - t_news > 180:
                t_news = time.time(); evs += ev_news(st)
            if time.time() - t_mov > 300:
                t_mov = time.time(); evs += ev_movers(st)
            for p in st["pos"]:
                if now() - p.get("t_check", 0) > 20 * 60_000:
                    p["t_check"] = now(); evs.append({"kind": "position", "s": p["s"], "note": "планова перевірка відкритої позиції"})
            for ev in evs[:6]:
                handle(st, ev, playbook)
            save_state(st)
        except SystemExit:
            raise
        except Exception as e:  # noqa: BLE001
            log("цикл:", type(e).__name__, str(e)[:200])
        time.sleep(30)


def check():
    """Перевірка ключа і моделі: список моделей + один короткий виклик."""
    if not KEY:
        raise SystemExit("Немає CLAUDE_KEY")
    try:
        ms = http_json(API + "/v1/models", headers={"x-api-key": KEY, "anthropic-version": API_VER}, timeout=30)
        ids = [m.get("id") for m in ms.get("data", [])]
        print("Доступні моделі:", ", ".join(ids[:12]))
        if MODEL not in ids:
            print("УВАГА: моделі %s немає у списку. Задай AGENT_MODEL однією з наведених." % MODEL)
    except Exception as e:  # noqa: BLE001
        print("Список моделей недоступний:", type(e).__name__, str(e)[:200])
    dec, usage = ask("ПОДІЯ: перевірка зв'язку. Даних немає. Відповідай skip.", "")
    print("Відповідь моделі:", normalize(dec, False), "| токени:", usage)
    print("OK")


if __name__ == "__main__":
    check() if len(sys.argv) > 1 and sys.argv[1] == "check" else main()
