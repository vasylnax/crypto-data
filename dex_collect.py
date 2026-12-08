"""Чи видно ракету на DEX раніше, ніж на ф'ючерсі. Для монет без споту на Binance, що мали ривок +100% за 72 год (research/dex_events.json):
контракт (CoinGecko) -> найбільший DEX-пул (GeckoTerminal) -> погодинні свічки пулу за ~6 місяців і 5-хвилинні навколо кожної події;
ф'ючерсні 5-хвилинні свічки Binance навколо події (архів). Пише <OUT>/<SYM>.json.gz."""
import csv, gzip, io, json, os, sys, time, urllib.error, urllib.request, zipfile
from datetime import datetime, timedelta, timezone
import onchain as O

OUT = os.environ.get("DEX_OUT", "/tmp/dex")
GT = "https://api.geckoterminal.com/api/v2"
NETS = {"binance-smart-chain": "bsc", "ethereum": "eth", "base": "base", "solana": "solana"}
UA = {"User-Agent": "Mozilla/5.0 crypto-data"}
_last = [0.0]


def gt(path):
    for i in range(4):
        w = 2.3 - (time.time() - _last[0])
        if w > 0:
            time.sleep(w)
        _last[0] = time.time()
        try:
            return O._req(GT + path, timeout=30)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            time.sleep(20 if e.code == 429 else 3)
        except Exception:  # noqa: BLE001
            time.sleep(3)
    return None


def base_of(sym):
    b, mult = sym[:-4], 1
    for pre, m in (("1000000", 1e6), ("1000", 1e3), ("1M", 1e6)):
        if b.startswith(pre):
            return b[len(pre):], m
    return b, mult


def contract(sym, px):
    b, mult = base_of(sym)
    cands = [c for c in O._cg_list() if c.get("symbol", "").lower() == b.lower() and any(k in NETS and v for k, v in (c.get("platforms") or {}).items())]
    if not cands:
        return None
    mk = {}
    for _ in range(3):
        try:
            for m in O._req("https://api.coingecko.com/api/v3/coins/markets?vs_currency=usd&ids=" + ",".join(c["id"] for c in cands[:50])):
                mk[m["id"]] = m
            break
        except Exception:  # noqa: BLE001
            time.sleep(25)
    def score(c):
        p = (mk.get(c["id"]) or {}).get("current_price")
        return (0 if (p and px and abs(p / (px / mult) - 1) < 0.2) else 1, -((mk.get(c["id"]) or {}).get("market_cap") or 0))
    c = sorted(cands, key=score)[0]
    ok = score(c)[0] == 0
    plats = [(NETS[k], v) for k, v in (c.get("platforms") or {}).items() if k in NETS and v]
    return {"id": c["id"], "price_match": ok, "plats": plats, "mult": mult}


def best_pool(plats):
    best = None
    for net, addr in plats:
        d = gt("/networks/%s/tokens/%s/pools?page=1" % (net, addr))
        for p in (d or {}).get("data", []):
            a = p["attributes"]
            liq = float(a.get("reserve_in_usd") or 0)
            if not best or liq > best["liq"]:
                best = {"net": net, "pool": a["address"], "liq": liq, "name": a.get("name"), "token": addr,
                        "base_is_token": (p.get("relationships", {}).get("base_token", {}).get("data", {}).get("id", "").lower().endswith(addr.lower()))}
    return best


def ohlcv(pool, tf, agg, before, pages, token):
    out, b = [], before
    for _ in range(pages):
        d = gt("/networks/%s/pools/%s/ohlcv/%s?aggregate=%d&limit=1000&before_timestamp=%d&currency=usd&token=%s" % (pool["net"], pool["pool"], tf, agg, b, token))
        rows = (((d or {}).get("data") or {}).get("attributes") or {}).get("ohlcv_list") or []
        if not rows:
            break
        out += rows
        b = int(min(r[0] for r in rows)) - 1
        if len(rows) < 900:
            break
    return sorted({int(r[0]): [int(r[0])] + [float(x) for x in r[1:6]] for r in out}.values())


def fut_5m(sym, day):
    url = "https://data.binance.vision/data/futures/um/daily/klines/%s/5m/%s-5m-%s.zip" % (sym, sym, day)
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40) as r:
            z = zipfile.ZipFile(io.BytesIO(r.read()))
        rows = list(csv.reader(io.StringIO(z.read(z.namelist()[0]).decode())))
    except Exception:  # noqa: BLE001
        return []
    out = []
    for r in rows:
        if not r[0][:1].isdigit():
            continue
        ts = int(r[0])
        if ts > 10 ** 14:
            ts //= 1000
        out.append([ts // 1000, float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[7])])
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    cfg = json.load(open("research/dex_events.json"))
    only = set(sys.argv[2:]) if len(sys.argv) > 2 else None
    syms = sorted(cfg["events"])
    if sys.argv[1:2] == ["TEST"]:
        syms = syms[:3]
    log, now = {}, int(time.time())
    for sym in syms:
        if only and sym not in only:
            continue
        try:
            c = contract(sym, cfg["last_px"].get(sym))
            if not c:
                log[sym] = "no contract"; continue
            pool = best_pool(c["plats"])
            if not pool or pool["liq"] < 20000:
                log[sym] = "no pool (%s)" % (pool and round(pool["liq"])); continue
            hourly = ohlcv(pool, "hour", 1, now, 5, "base" if pool["base_is_token"] else "quote")
            evs = []
            for e in cfg["events"][sym]:
                t0 = e["t"] * 3600
                m5 = ohlcv(pool, "minute", 5, t0 + 36 * 3600, 1, "base" if pool["base_is_token"] else "quote")
                f5 = []
                for dd in range(-2, 3):
                    f5 += fut_5m(sym, (datetime.fromtimestamp(t0, timezone.utc) + timedelta(days=dd)).strftime("%Y-%m-%d"))
                evs.append(dict(e, dex5=m5, fut5=[x for x in f5 if t0 - 48 * 3600 <= x[0] <= t0 + 36 * 3600]))
            with gzip.open(os.path.join(OUT, sym + ".json.gz"), "wt") as f:
                json.dump({"s": sym, "cg": c, "pool": pool, "hourly": hourly, "events": evs}, f, separators=(",", ":"))
            log[sym] = "ok liq=%d hourly=%d ev=%d dex5=%s match=%s" % (pool["liq"], len(hourly), len(evs), [len(x["dex5"]) for x in evs], c["price_match"])
        except Exception as e:  # noqa: BLE001
            log[sym] = "crash %s %s" % (type(e).__name__, str(e)[:100])
        print(sym, log[sym], flush=True)
    json.dump({"finished": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "log": log}, open(os.path.join(OUT, "_log.json"), "w"), ensure_ascii=False)


if __name__ == "__main__":
    main()
