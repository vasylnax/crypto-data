"""Старт торгів нових пар на Upbit (KRW) і Coinbase (USD) → хвилинні свічки ф'ючерса Binance навколо старту. Вихід /tmp/up/events.npz, _log.json (гілка bt-up).
Гіпотези — research/HYPOTHESES.md (09.12.2026)."""
import json, os, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
import numpy as np
from liq_collect import klines

OUT = "/tmp/up"; os.makedirs(OUT, exist_ok=True)
UA = {"User-Agent": "Mozilla/5.0 crypto-data", "Accept": "application/json"}
FROM = datetime(2023, 11, 1, tzinfo=timezone.utc); PRE, POST = 720, 4320


def get(u, tries=5, pause=0.12):
    for i in range(tries):
        try:
            time.sleep(pause)
            with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30) as r:
                j = json.loads(r.read())
                return None if isinstance(j, dict) and "error" in j else j
        except urllib.error.HTTPError as e:
            if e.code in (400, 404):
                return None
            time.sleep(1.5 + 2 * i)
        except Exception:  # noqa: BLE001
            time.sleep(1 + i)
    return None


def iso(d):
    return d.strftime("%Y-%m-%dT%H:%M:%SZ")


def pt(s):
    return datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)


def upbit(base="https://api.upbit.com", name="upbit", iso=iso):
    """Перша хвилина торгів нових пар KRW. iso — формат параметра to (Bithumb приймає лише корейський час без Z)."""
    out = []; M = get(base + "/v1/market/all") or []
    for m in sorted(x["market"] for x in M if x["market"].startswith("KRW-")):
        mo = get(base + "/v1/candles/months?market=%s&count=200" % m)
        if not mo:
            continue
        first = min(pt(c["candle_date_time_utc"]) for c in mo)
        if first < FROM - timedelta(days=31) or len(mo) >= 200:
            continue
        nxt = (first.replace(day=1) + timedelta(days=62)).replace(day=1)
        dd = get(base + "/v1/candles/days?market=%s&count=200&to=%s" % (m, iso(nxt)))
        if not dd:
            continue
        d0 = min(pt(c["candle_date_time_utc"]) for c in dd)
        hh = get(base + "/v1/candles/minutes/60?market=%s&count=30&to=%s" % (m, iso(d0 + timedelta(days=1))))
        h0 = min(pt(c["candle_date_time_utc"]) for c in hh) if hh else d0
        mm = get(base + "/v1/candles/minutes/1?market=%s&count=70&to=%s" % (m, iso(h0 + timedelta(hours=1))))
        t0 = min(pt(c["candle_date_time_utc"]) for c in mm) if mm else h0
        if t0 >= FROM:
            out.append((name, m[4:], t0))
    return out


def coinbase():
    out = []; P = get("https://api.exchange.coinbase.com/products") or []
    cz = lambda pid, g, a, b: get("https://api.exchange.coinbase.com/products/%s/candles?granularity=%d&start=%s&end=%s" % (pid, g, iso(a), iso(b)))
    end = datetime.now(timezone.utc)
    for p in sorted(P, key=lambda x: x["id"]):
        if p.get("quote_currency") != "USD":
            continue
        pid = p["id"]
        if cz(pid, 86400, FROM - timedelta(days=90), FROM - timedelta(days=1)):
            continue                                                  # торгувалась і раніше
        a = FROM; d0 = None
        while a < end and d0 is None:
            c = cz(pid, 86400, a, min(a + timedelta(days=299), end))
            if c:
                d0 = datetime.fromtimestamp(min(x[0] for x in c), timezone.utc)
            a += timedelta(days=299)
        if d0 is None:
            continue
        t0 = None
        for k in range(5):
            c = cz(pid, 60, d0 + timedelta(minutes=300 * k), d0 + timedelta(minutes=300 * k + 299))
            if c:
                t0 = datetime.fromtimestamp(min(x[0] for x in c), timezone.utc); break
        out.append(("coinbase", p["base_currency"], t0 or d0))
    return out


def prices(ev, ex):
    exch, tk, t0 = ev; d = t0.date(); m = t0.hour * 60 + t0.minute
    for s in (tk + "USDT", "1000" + tk + "USDT", "1000000" + tk + "USDT"):
        K = list(ex.map(lambda k: klines(s, d + timedelta(days=k)), (-1, 0, 1, 2, 3)))
        if K[0] is None or K[1] is None or K[2] is None:
            continue
        P = np.concatenate([k if k is not None else np.full((1440, 5), np.nan) for k in K]); i = 1440 + m
        return s, P[i - PRE:i + POST].astype(np.float32)
    return None, None


if __name__ == "__main__":
    SRC = os.environ.get("UP_SRC") or "upbit,coinbase"; E = []; C = []
    if "upbit" in SRC:
        E = upbit(); print("upbit", len(E), flush=True)
    if "bithumb" in SRC:
        E += upbit("https://api.bithumb.com", "bithumb", lambda d: (d + timedelta(hours=9)).strftime("%Y-%m-%dT%H:%M:%S")); print("bithumb", len(E), E[:3], flush=True)
    if "coinbase" in SRC:
        C = coinbase(); print("coinbase", len(C), flush=True)
    rows = []; log = []
    with ThreadPoolExecutor(5) as ex:
        for ev in E + C:
            if ev[2].date() > date.today() - timedelta(days=2):
                continue
            try:
                s, k = prices(ev, ex)
            except Exception as e:  # noqa: BLE001
                s, k = None, None; print("помилка", ev, type(e).__name__, str(e)[:100], flush=True)
            log.append({"exch": ev[0], "ticker": ev[1], "t": iso(ev[2]), "sym": s}); print(log[-1], flush=True)
            if s:
                rows.append((ev[0], ev[1], s, int(ev[2].timestamp() // 60), k))
    if rows:
        np.savez_compressed(OUT + "/events.npz", exch=np.array([r[0] for r in rows]), ticker=np.array([r[1] for r in rows]), sym=np.array([r[2] for r in rows]),
                            t=np.array([r[3] for r in rows], dtype=np.int64), k=np.stack([r[4] for r in rows]))
    json.dump({"finished": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "upbit": len(E), "coinbase": len(C), "with_futures": len(rows), "log": log}, open(OUT + "/_log.json", "w"), ensure_ascii=False, indent=0)
