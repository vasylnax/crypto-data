#!/usr/bin/env python3
"""Записувач ринку: те, чого немає в безкоштовних архівах Binance.
1) Стакан ф'ючерсів кожні 5 хвилин по всіх ліквідних USDT-монетах (стислі показники глибини і великі заявки).
2) Потік ліквідацій (усі монети, наживо).
3) Відкритий інтерес і ціна кожні 5 хвилин із власним часом заміру (PI3: в архіві Binance час заміру OI під підозрою).
Файли: <DATA>/book-РРРР-ММ-ДД.csv, liq-РРРР-ММ-ДД.csv, oi-РРРР-ММ-ДД.csv. Завершені дні стискаються і викладаються в гілку bot-log (data/).
Ключі біржі не використовує. Потрібен лише GH_TOKEN для викладання (без нього просто пише на диск)."""
import asyncio, base64, gzip, json, os, threading, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor

E = os.environ.get
DATA = E("COLLECT_DIR", "/var/lib/altbot/data")
API = "https://fapi.binance.com"
# З 23.04.2026 Binance віддає ринкові потоки ф'ючерсів лише під /market; старий /ws приймає з'єднання, але мовчить,
# тому його прибрано (10.12.2026): після кожного обриву записувач ішов на /ws і 20 хв нічого не писав.
WS_URLS = ["wss://fstream.binance.com/market/ws/!forceOrder@arr", "wss://fstream.binance.com/market/stream?streams=!forceOrder@arr"]
WS_SILENCE = 300                     # якщо стільки секунд немає жодної ліквідації по всьому ринку — з'єднання мертве, перепідключитись
ME = os.path.abspath(__file__); ME_MTIME = os.path.getmtime(ME)
MIN_QV = float(E("MIN_QV", "3000000"))
EVERY = 300; OFFSET = 180            # раунди о xx:03, xx:08, ... (не збігаються зі сканом бота)
KEEP_DAYS = 45
ST = {"started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "book_rows": 0, "liq_rows": 0, "oi_rows": 0, "rounds": 0, "errors": [], "ws": None}
LOCK = threading.Lock()


def log(*a):
    print(time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()), *a, flush=True)


def err(msg):
    ST["errors"] = (ST["errors"] + [time.strftime("%H:%M:%S ", time.gmtime()) + str(msg)[:160]])[-15:]
    log("помилка:", msg)


def get(path, timeout=10):
    with urllib.request.urlopen(urllib.request.Request(API + path, headers={"User-Agent": "altcollector"}), timeout=timeout) as r:
        return json.loads(r.read().decode())


def day(ts=None):
    return time.strftime("%Y-%m-%d", time.gmtime(ts))


def append(kind, rows):
    if not rows:
        return
    with LOCK:
        with open(os.path.join(DATA, "%s-%s.csv" % (kind, day())), "a") as f:
            f.write("".join(",".join(str(x) for x in r) + "\n" for r in rows))


def symbols():
    info = get("/fapi/v1/exchangeInfo", 20)["symbols"]
    ok = {s["symbol"] for s in info if s.get("status") == "TRADING" and s.get("contractType") == "PERPETUAL" and s.get("quoteAsset") == "USDT"
          and s.get("underlyingType") in (None, "COIN")}
    return sorted(t["symbol"] for t in get("/fapi/v1/ticker/24hr", 20) if t["symbol"] in ok and float(t["quoteVolume"]) >= MIN_QV)


def book_row(sym, ts, d):
    """Стислий опис стакана: спред, глибина в $ у межах 0.5/1/2% від середини, охоплення, дві найбільші заявки з кожного боку."""
    bids = [(float(p), float(q)) for p, q in d["bids"]]; asks = [(float(p), float(q)) for p, q in d["asks"]]
    if not bids or not asks:
        return None
    mid = (bids[0][0] + asks[0][0]) / 2
    def side(lv, sign):
        dep = [round(sum(p * q for p, q in lv if sign * (p / mid - 1) <= w)) for w in (0.005, 0.01, 0.02)]
        cov = round(abs(lv[-1][0] / mid - 1) * 100, 2)
        walls = sorted(lv, key=lambda x: -x[0] * x[1])[:2]
        w = []
        for p, q in walls:
            w += [round((p / mid - 1) * 100, 3), round(p * q)]
        return dep + [cov] + (w + [0, 0, 0, 0])[:4]
    return [ts, sym, "%.8g" % mid, round((asks[0][0] / bids[0][0] - 1) * 1e4, 2)] + side(bids, -1) + side(asks, 1)


BOOK_HEAD = "ts,sym,mid,spread_bp,bid05,bid1,bid2,bid_cov_pct,bw1_pct,bw1_usd,bw2_pct,bw2_usd,ask05,ask1,ask2,ask_cov_pct,aw1_pct,aw1_usd,aw2_pct,aw2_usd"
LIQ_HEAD = "ts_ms,sym,side,qty,avg_price,usd"
OI_HEAD = "ts_ms,sym,oi,oi_time_ms,price"
HEADS = {"book": BOOK_HEAD, "liq": LIQ_HEAD, "oi": OI_HEAD}


def oi_round(syms):
    """OI по кожній монеті (час заміру — з відповіді біржі) і одразу після — ціни всіх монет одним запитом."""
    def one(s):
        try:
            time.sleep(0.03)
            d = get("/fapi/v1/openInterest?symbol=%s" % s, 5)
            return [int(time.time() * 1000), s, d["openInterest"], d.get("time", "")]
        except urllib.error.HTTPError as e:
            if e.code in (418, 429):
                raise
            return None
        except Exception:  # noqa: BLE001
            return None
    with ThreadPoolExecutor(4) as ex:
        rows = [r for r in ex.map(one, syms) if r]
    try:
        px = {t["symbol"]: t["price"] for t in get("/fapi/v1/ticker/price", 10)}
    except Exception:  # noqa: BLE001
        px = {}
    rows = [r + [px.get(r[1], "")] for r in rows]
    append("oi", rows); ST["oi_rows"] += len(rows); ST["last_oi"] = [int(time.time()), len(rows), len(syms)]


def book_round(syms):
    ts = int(time.time())
    def one(s):
        try:
            time.sleep(0.05)
            return book_row(s, ts, get("/fapi/v1/depth?symbol=%s&limit=100" % s))
        except urllib.error.HTTPError as e:
            if e.code in (418, 429):
                raise
            return None
        except Exception:  # noqa: BLE001
            return None
    with ThreadPoolExecutor(3) as ex:
        rows = [r for r in ex.map(one, syms) if r]
    append("book", rows); ST["book_rows"] += len(rows); ST["rounds"] += 1; ST["last_round"] = [ts, len(rows), len(syms)]


async def liq_loop():
    try:
        import websockets
    except Exception as e:  # noqa: BLE001
        err("немає бібліотеки websockets, ліквідації не пишуться: %s" % e); return
    i = 0
    while True:
        url = WS_URLS[i % len(WS_URLS)]
        try:
            async with websockets.connect(url, ping_interval=20, ping_timeout=20, close_timeout=5) as ws:
                ST["ws"] = url; log("ліквідації: підключено", url); t0 = time.time(); n = 0
                while True:
                    try:
                        msg = await asyncio.wait_for(ws.recv(), timeout=WS_SILENCE)
                    except asyncio.TimeoutError:
                        err("ws мовчить %d с: %s" % (WS_SILENCE, url.split("fstream.binance.com")[1])); i += 1; break
                    o = json.loads(msg)
                    for ev in (o if isinstance(o, list) else [o]):
                        ev = ev.get("data") or ev                      # комбінований потік загортає подію в {stream, data}
                        x = ev.get("o") or {}
                        if not x.get("s"):
                            continue
                        ap = float(x.get("ap") or x.get("p") or 0); q = float(x.get("z") or x.get("q") or 0)
                        append("liq", [[x.get("T") or ev.get("E"), x["s"], x.get("S"), q, ap, round(ap * q, 1)]]); ST["liq_rows"] += 1; n += 1
        except Exception as e:  # noqa: BLE001
            err("ws %s: %s %s" % (url.split("/")[3], type(e).__name__, str(e)[:80])); i += 1
        ST["ws"] = None
        await asyncio.sleep(10)


def gh(method, path, body=None):
    req = urllib.request.Request("https://api.github.com/repos/" + E("GH_REPO", "vasylnax/crypto-data") + path, method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": "Bearer " + E("GH_TOKEN", ""), "Accept": "application/vnd.github+json",
                                          "Content-Type": "application/json", "User-Agent": "altcollector"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode() or "{}")


def gh_put(name, raw):
    path = "/contents/botlog/" + name
    try:
        sha = gh("GET", path + "?ref=bot-log").get("sha")
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
        sha = None
    body = {"message": "collector " + name, "branch": "bot-log", "content": base64.b64encode(raw).decode()}
    if sha:
        body["sha"] = sha
    gh("PUT", path, body)


def tail(path, n=3):
    try:
        with open(path) as f:
            return f.readlines()[-n:]
    except Exception:  # noqa: BLE001
        return []


def publish():
    """Раз на годину: короткий стан + завершені дні (gzip) у гілку bot-log; старі локальні файли видаляються."""
    if not E("GH_TOKEN"):
        return
    try:
        try:
            gh("GET", "/git/ref/heads/bot-log")
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            gh("POST", "/git/refs", {"ref": "refs/heads/bot-log", "sha": gh("GET", "/git/ref/heads/main")["object"]["sha"]})
        today = day()
        files = sorted(f for f in os.listdir(DATA) if f.endswith(".csv"))
        st = dict(ST, updated=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                  files={f: os.path.getsize(os.path.join(DATA, f)) for f in files},
                  book_tail=tail(os.path.join(DATA, "book-%s.csv" % today)), liq_tail=tail(os.path.join(DATA, "liq-%s.csv" % today)))
        gh_put("collector.json", json.dumps(st, ensure_ascii=False, indent=1).encode())
        for f in files:
            d = f[-14:-4]
            p = os.path.join(DATA, f)
            if d >= today:
                continue
            if not os.path.exists(p + ".sent"):
                head = HEADS.get(f.split("-")[0], LIQ_HEAD) + "\n"
                with LOCK:
                    raw = gzip.compress((head + open(p).read()).encode(), 9)
                gh_put("data/" + f + ".gz", raw); open(p + ".sent", "w").close(); log("викладено", f, len(raw))
            if time.time() - os.path.getmtime(p) > KEEP_DAYS * 86400:
                os.remove(p); os.remove(p + ".sent")
    except Exception as e:  # noqa: BLE001
        err("publish: %s %s" % (type(e).__name__, getattr(e, "code", "")))


def code_changed():
    """True, якщо файл записувача на диску новіший за той, з яким процес стартував (бот підтягнув оновлення)."""
    try:
        return os.path.getmtime(ME) != ME_MTIME
    except OSError:
        return False


def main():
    os.makedirs(DATA, exist_ok=True)
    threading.Thread(target=lambda: asyncio.run(liq_loop()), daemon=True).start()
    syms, t_syms, t_pub = [], 0, 0
    log("записувач запущено, дані:", DATA)
    while True:
        now = time.time()
        time.sleep(max(1, EVERY - ((now - OFFSET) % EVERY)))
        try:
            if time.time() - t_syms > 3600 or not syms:
                syms = symbols(); t_syms = time.time(); log("монет:", len(syms))
            try:
                oi_round(syms)                                              # спершу OI (кілька секунд), потім стакан
            except urllib.error.HTTPError:
                raise
            except Exception as e:  # noqa: BLE001
                err("oi: %s %s" % (type(e).__name__, str(e)[:100]))
            book_round(syms)
        except urllib.error.HTTPError as e:
            err("book: HTTP %s — пауза 10 хв" % e.code); time.sleep(600)
        except Exception as e:  # noqa: BLE001
            err("book: %s %s" % (type(e).__name__, str(e)[:100]))
        if time.time() - t_pub > 3500:
            t_pub = time.time(); publish()
        if code_changed():
            log("код записувача оновлено (/update) — перезапуск"); publish(); os._exit(0)      # systemd (Restart=always) запустить нову версію


if __name__ == "__main__":
    main()
