"""Сліди великих гравців на споті з архіву всіх угод Binance (aggTrades), по днях.
Для кожної монети й дня: обсяг покупок/продажів по ринку окремо для великих (>= $5k, >= $20k, топ-1% дня) і дрібних (< $500) ордерів;
поглинання (години, де по ринку продавали, а ціна не впала — і навпаки); частка обсягу з однакових повторюваних ордерів (алгоритм).
Пише data/agg/<SYM>.json.gz. Уже зібране пропускає."""
import gzip, io, json, os, re, sys, time, urllib.error, urllib.request, zipfile
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import date, timedelta
import numpy as np
import pandas as pd

UA = {"User-Agent": "Mozilla/5.0 crypto-data"}
ARC = "https://data.binance.vision/data/spot/daily/aggTrades"
S3 = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "agg")
COLS = ["day", "o", "h", "l", "c", "qv", "n", "buy", "sell", "b5b", "b5s", "b20b", "b20s", "relb", "rels", "smb", "sms",
        "abs_sell", "abs_buy", "repb", "reps", "med"]
SKIP = {"BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT", "DOGEUSDT", "USDCUSDT", "FDUSDUSDT", "TUSDUSDT", "USD1USDT",
        "USDEUSDT", "PAXGUSDT", "EURUSDT", "BUSDUSDT", "USDPUSDT", "DAIUSDT", "XUSDUSDT", "BFUSDUSDT"}
MAXZIP = 12_000_000


def fetch(url, timeout=60, tries=3):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            time.sleep(1 + i)
        except Exception:  # noqa: BLE001
            time.sleep(1 + i)
    return None


def listing(prefix):
    out, marker = [], ""
    for _ in range(30):
        raw = fetch(S3 + "?delimiter=/&prefix=" + prefix + ("&marker=" + marker if marker else ""))
        if not raw:
            break
        txt = raw.decode()
        out += re.findall(r"<Prefix>" + re.escape(prefix) + r"([A-Z0-9]+)/</Prefix>", txt)
        m = re.search(r"<NextMarker>([^<]+)</NextMarker>", txt)
        if "<IsTruncated>true" not in txt or not m:
            break
        marker = urllib.request.quote(m.group(1), safe="")
    return set(out)


def rep_share(oqty, oq):
    if len(oq) < 50:
        return 0.0
    vals, inv, cnt = np.unique(np.round(oqty, 8), return_inverse=True, return_counts=True)
    vol = np.bincount(inv, weights=oq)
    ok = np.flatnonzero(cnt >= 20)
    if not len(ok):
        return 0.0
    top = ok[np.argsort(-cnt[ok])[:3]]
    return float(vol[top].sum() / oq.sum())


def features(zbytes, day):
    try:
        z = zipfile.ZipFile(io.BytesIO(zbytes))
        raw = z.read(z.namelist()[0])
    except Exception:  # noqa: BLE001
        return None
    skip = 0 if raw[:1].isdigit() else 1
    try:
        df = pd.read_csv(io.BytesIO(raw), header=None, skiprows=skip, usecols=[1, 2, 5, 6], names=["p", "q", "t", "m"],
                         dtype={"p": "float64", "q": "float64", "t": "int64"})
    except Exception:  # noqa: BLE001
        return None
    if len(df) < 20:
        return None
    p = df.p.values; qty = df.q.values; t = df.t.values
    m = df.m.values
    m = (m == True) | (m == "True") | (m == "true")  # noqa: E712
    if t[0] > 10 ** 14:
        t = t // 1000
    quote = p * qty
    key = t * 2 + m
    starts = np.r_[0, np.flatnonzero(np.diff(key) != 0) + 1]
    oq = np.add.reduceat(quote, starts); oqty = np.add.reduceat(qty, starts); om = m[starts]
    hr = ((t[starts] // 3600000) % 24).astype(int)
    b = ~om
    thr = np.quantile(oq, 0.99)
    signed = np.where(b, oq, -oq)
    net_h = np.bincount(hr, weights=signed, minlength=24)
    th = ((t // 3600000) % 24).astype(int)
    first = np.full(24, np.nan); last = np.full(24, np.nan)
    idx_first = np.r_[0, np.flatnonzero(np.diff(th) != 0) + 1]
    first[th[idx_first]] = p[idx_first]
    idx_last = np.r_[idx_first[1:] - 1, len(p) - 1]
    last[th[idx_last]] = p[idx_last]
    okh = ~np.isnan(first)
    abs_sell = float(-net_h[okh & (net_h < 0) & (last >= first)].sum())
    abs_buy = float(net_h[okh & (net_h > 0) & (last <= first)].sum())
    r = lambda x: round(float(x))  # noqa: E731
    return [day, float(p[0]), float(p.max()), float(p.min()), float(p[-1]), r(quote.sum()), int(len(oq)),
            r(oq[b].sum()), r(oq[om].sum()),
            r(oq[b & (oq >= 5000)].sum()), r(oq[om & (oq >= 5000)].sum()),
            r(oq[b & (oq >= 20000)].sum()), r(oq[om & (oq >= 20000)].sum()),
            r(oq[b & (oq >= thr)].sum()), r(oq[om & (oq >= thr)].sum()),
            r(oq[b & (oq < 500)].sum()), r(oq[om & (oq < 500)].sum()),
            r(abs_sell), r(abs_buy), round(rep_share(oqty[b], oq[b]), 4), round(rep_share(oqty[om], oq[om]), 4),
            round(float(np.median(oq)), 2)]


def one(args):
    sym, ndays, deadline = args
    path = os.path.join(OUT, sym + ".json.gz")
    if os.path.exists(path):
        return sym, "skip"
    if time.time() > deadline:
        return sym, "budget"
    end = date.today() - timedelta(days=2)
    days = [end - timedelta(days=i) for i in range(ndays)]
    url = lambda d: ARC + "/" + sym + "/" + sym + "-aggTrades-" + d.isoformat() + ".zip"  # noqa: E731
    big = 0
    for d in (days[3], days[min(40, ndays - 1)], days[min(150, ndays - 1)]):
        z = fetch(url(d))
        if z and len(z) > MAXZIP:
            big += 1
    if big:
        return sym, "too big"
    def job(d):
        z = fetch(url(d))
        if not z:
            return None
        return features(z, d.toordinal() - 719163)
    with ThreadPoolExecutor(6) as ex:
        rows = [x for x in ex.map(job, days) if x]
    if len(rows) < 40:
        return sym, "few days (%d)" % len(rows)
    rows.sort()
    with gzip.open(path, "wt") as f:
        json.dump({"s": sym, "cols": COLS, "rows": rows}, f, separators=(",", ":"))
    return sym, "ok %d" % len(rows)


def main():
    os.makedirs(OUT, exist_ok=True)
    a = sys.argv[1:]
    mode = a[0] if a else "ALL"
    ndays = int(a[1]) if len(a) > 1 else 400
    shard = int(os.environ.get("SHARD", "0")); nsh = int(os.environ.get("NSHARDS", "1"))
    budget = int(os.environ.get("AGG_BUDGET", "15000"))
    spot = listing("data/spot/daily/aggTrades/")
    fut = listing("data/futures/um/daily/metrics/")
    syms = sorted(s for s in spot & fut if s.endswith("USDT") and s not in SKIP)
    if mode == "TEST":
        syms = [s for s in syms if s in ("NIGHTUSDT", "LISTAUSDT", "CKBUSDT", "FFUSDT")][:4] or syms[:3]
    mine = [s for i, s in enumerate(syms) if i % nsh == shard]
    print("universe", len(spot), len(fut), len(syms), "mine", len(mine), flush=True)
    t0 = time.time(); log = {}
    with ProcessPoolExecutor(4) as ex:
        for sym, st in ex.map(one, [(s, ndays, t0 + budget) for s in mine]):
            log[sym] = st
            print(sym, st, round(time.time() - t0), flush=True)
    with open(os.path.join(OUT, "_log%d.json" % shard), "w") as f:
        json.dump({"finished": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "secs": round(time.time() - t0), "mode": mode,
                   "mine": len(mine), "ok": sum(1 for v in log.values() if v.startswith("ok") or v == "skip"),
                   "left": sum(1 for v in log.values() if v == "budget"),
                   "bad": {k: v for k, v in log.items() if not (v.startswith("ok") or v == "skip")}}, f)


if __name__ == "__main__":
    main()
