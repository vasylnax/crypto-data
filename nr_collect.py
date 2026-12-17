"""HOLD для BNB Chain: 100 найбільших власників токена на 1-ше число місяця через NodeReal Historical Token Holder
(nr_historyTokenHolderSend / nr_getHistoryTokenHolder; лише BSC; не більше 5 запитів на хвилину). Ключ — лише в секреті NODEREAL_KEY.
План: research/replay/gr_tokens.json (мережа bsc-mainnet), дати — 1-ше число місяця від 11.2023 або з місяця появи ф'ючерса до 12.2026.
Додатково — дати перед сигналами L1 (поле extra у gr_tokens.json), ключ знімка — сама дата РРРР-ММ-ДД (стан на кінець доби).
Вихід: /tmp/nr/nr.json.gz {SYM: {"РРММ" або дата: {"blk": блок, "n": власників, "sup": сума, "top": [[адреса12, частка], ...]}}} → гілка bt-nr. Продовжує з місця зупинки."""
import base64, calendar, gzip, json, os, sys, time, urllib.error, urllib.request

KEY = (os.environ.get("NODEREAL_KEY") or "").strip()
if "/" in KEY:                                            # вставили цілу адресу вузла — беремо останню частину
    KEY = [p for p in KEY.rstrip("/").split("/") if p][-1]
API = "https://open-platform.nodereal.io/%s/tokenholder/" % KEY
RPCS = ["https://bsc-rpc.publicnode.com", "https://bsc-dataseed.bnbchain.org", "https://bsc.drpc.org", "https://1rpc.io/bnb"]
OUT = "/tmp/nr"; FN = OUT + "/nr.json.gz"; LIMIT = int(os.environ.get("NR_LIMIT") or 4); T_END = time.time() + float(os.environ.get("NR_MINUTES") or 320) * 60
UA = {"User-Agent": "Mozilla/5.0 crypto-data", "Content-Type": "application/json"}


def post(url, method, params, timeout=60):
    req = urllib.request.Request(url, json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode(), UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def rpc(method, params):
    last = None
    for k in range(3):
        for u in RPCS:
            try:
                d = post(u, method, params, 30)
                if d.get("result") is not None:
                    return d["result"]
                last = str(d.get("error"))[:100]
            except Exception as e:  # noqa: BLE001
                last = repr(e)[:100]
        time.sleep(1 + k)
    raise RuntimeError("вузли BSC не відповіли: %s" % last)


def block_at(ts, hi):
    lo = 1
    while lo < hi:
        m = (lo + hi) // 2
        if int(rpc("eth_getBlockByNumber", [hex(m), False])["timestamp"], 16) < ts:
            lo = m + 1
        else:
            hi = m
    return lo


T_NR = [0.0]


def nr(method, params):
    """Виклик NodeReal; у журнал — лише код і початок відповіді (без ключа). Обмеження сервісу — 5 запитів на хвилину на ВСІ виклики разом,
    тому між будь-якими двома викликами щонайменше 14 с; на 429 чекаємо хвилину й повторюємо."""
    for k in range(6):
        time.sleep(max(0.0, 14 - (time.time() - T_NR[0]))); T_NR[0] = time.time()
        try:
            return post(API, method, params)
        except urllib.error.HTTPError as e:
            body = e.read()[:200].decode("utf-8", "replace")
            if e.code == 429 and k < 5:
                time.sleep(60); continue
            return {"http": e.code, "body": body}
        except Exception as e:  # noqa: BLE001
            return {"http": -1, "body": repr(e)[:160].replace(KEY, "***")}


def num(x):
    if isinstance(x, (int, float)):
        return float(x)
    x = str(x)
    return float(int(x, 16)) if x.lower().startswith("0x") else float(x)


def shape(link):
    """Форма посилання для журналу: вузол і шлях, довгі шматки вкорочено."""
    import re
    return re.sub(r"[0-9a-fA-F]{12,}", lambda m: m.group(0)[:6] + "…", str(link).split("?")[0])[:160] + (" ?…(%d)" % len(str(link).split("?", 1)[1]) if "?" in str(link) else "")


def holders(link):
    link = str(link).strip(); b64 = False
    if not link.startswith("http"):
        link = base64.b64decode(link + "=" * (-len(link) % 4)).decode().strip(); b64 = True
    raw = None; last = ""
    how = ""
    for k in range(4):                                      # файл може з'явитись трохи пізніше, ніж статус «готово»
        # спершу посилання як є (з підписом); якщо підпис сервісу не має прав — те саме посилання без підпису (тека /public/, як у прикладі з їхньої документації)
        for name, url in (("з підписом", link), ("без підпису", link.split("?")[0])):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA["User-Agent"]}), timeout=600) as r:
                    raw = r.read()
                how = name; break
            except urllib.error.HTTPError as e:
                last += " | %s: HTTP %d %s" % (name, e.code, e.read()[:700].decode("utf-8", "replace").replace("\n", " ")[150:620])
            except Exception as e:  # noqa: BLE001
                last += " | %s: %s" % (name, repr(e)[:160])
        if raw is not None:
            break
        last = last[-900:]; time.sleep(20)
    if raw is None:
        raise RuntimeError("файл не віддали: %s | посилання (base64: %s): %s" % (last, b64, shape(link)))
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    d = json.loads(raw); hs = d.get("holders") if isinstance(d, dict) else d
    return [(str(h.get("account") or h.get("address") or "").lower(), num(h.get("balance") or 0)) for h in (hs or [])], (how, len(raw), list(d.keys())[:6] if isinstance(d, dict) else "list", str(hs[0])[:160] if hs else "")


def plan():
    G = [g for g in json.load(open("research/replay/gr_tokens.json")) if g["chain"] == "bsc-mainnet"]; out = []
    for g in sorted(G, key=lambda x: x["s"]):
        y, m = max((2023, 11), tuple(int(v) for v in g["d0"].split("-")[:2]))
        m += 1                                              # перший знімок — 1-ше число наступного місяця після появи
        if m > 12:
            y, m = y + 1, 1
        while (y, m) <= (2026, 12):
            out.append((g["s"], g["addr"].lower(), "%02d%02d" % (y % 100, m), calendar.timegm((y, m, 1, 0, 0, 0)))); m += 1
            if m > 12:
                y, m = y + 1, 1
        for d in g.get("extra") or []:                      # дати перед сигналами L1 (за 31, 8 і 1 день): знімок на кінець цієї доби
            yy, mm, dd = (int(v) for v in d.split("-")); out.append((g["s"], g["addr"].lower(), d, calendar.timegm((yy, mm, dd, 0, 0, 0)) + 86400))
    return out


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    if not KEY:
        print("немає секрету NODEREAL_KEY"); sys.exit(1)
    print("ключ: довжина %d, лише літери й цифри: %s" % (len(KEY), KEY.isalnum()))
    D = json.load(gzip.open(FN, "rt")) if os.path.exists(FN) else {}
    P = plan(); todo = [p for p in P if p[2] not in D.get(p[0], {})]; todo.sort(key=lambda p: (0 if "-" in p[2] else 1, -p[3], p[0]))      # спершу дати перед сигналами L1, далі місяці від свіжих
    print("у плані %d знімків на %d монетах; зроблено %d; лишилось %d; за цей запуск до %d" % (len(P), len({p[0] for p in P}), len(P) - len(todo), len(todo), LIMIT))
    head = int(rpc("eth_blockNumber", []), 16); BL = {}; done = err = 0
    for sym, addr, ym, ts in todo[:LIMIT]:
        if time.time() > T_END:
            print("час вийшов"); break
        if ym not in BL:
            BL[ym] = block_at(ts, head)
        blk = hex(BL[ym])
        r = nr("nr_historyTokenHolderSend", [addr, blk]); rid = r.get("result")
        if not isinstance(rid, str) or not rid:
            err += 1; print(sym, ym, "send:", json.dumps(r)[:220], flush=True)
            if err >= 5 and done == 0:
                print("зупинка: п'ять помилок поспіль без жодного успіху"); break
            continue
        st = None; res = None
        for k in range(60):                                 # до ~15 хв на знімок (виклики самі тримають паузу 14 с)
            g = nr("nr_getHistoryTokenHolder", [addr, blk, rid]); res = g.get("result") if isinstance(g.get("result"), dict) else None; st = res.get("status") if res else g
            if res and st in (0, 1, 3):
                break
        if not res or st != 1 or not res.get("links"):
            err += 1; print(sym, ym, "get:", json.dumps(st if not res else res)[:220], flush=True); continue
        try:
            H = []; info = None
            for ln in res["links"]:
                h, info = holders(ln); H += h
        except Exception as e:  # noqa: BLE001
            err += 1; print(sym, ym, "файл:", str(e)[:520].replace(KEY, "***"), "| посилань", len(res["links"]), flush=True); continue
        H = [x for x in H if x[1] > 0]; H.sort(key=lambda x: -x[1]); sup = sum(b for a, b in H if not a.startswith("0x0000000000000000000000000000000000000000")) or 1.0
        D.setdefault(sym, {})[ym] = {"blk": BL[ym], "n": len(H), "sup": sup, "top": [[a[:12], round(b / sup, 7)] for a, b in H[:100]]}; done += 1
        if done <= 3:
            print(sym, ym, "ok: власників %d, топ-1 %.4f, файл %s" % (len(H), H[0][1] / sup if H else 0, info), flush=True)
        if done % 20 == 0:
            json.dump(D, gzip.open(FN + ".tmp", "wt")); os.replace(FN + ".tmp", FN); print("збережено", done, flush=True)
    json.dump(D, gzip.open(FN + ".tmp", "wt")); os.replace(FN + ".tmp", FN)
    print("готово: знімків за запуск %d, помилок %d; усього у файлі %d на %d монетах" % (done, err, sum(len(v) for v in D.values()), len(D)))
