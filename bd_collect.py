"""Історія глибини стакана ф'ючерсів Binance (архів bookDepth: глибина в межах ±0.2/1/2/3/4/5% кожні ~30 с) -> погодинні середні.
Пише <OUT>/<SYM>.npz: t (година UNIX), d[n,12] — середній обсяг у $ на рівнях -5,-4,-3,-2,-1,-0.2,+0.2,+1,+2,+3,+4,+5 (накопичений від ціни)."""
import io, json, os, re, sys, time, urllib.error, urllib.request, zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
import numpy as np, pandas as pd

UA = {"User-Agent": "Mozilla/5.0 crypto-data"}
BASE = "https://data.binance.vision/data/futures/um/daily/bookDepth"
S3 = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
OUT = os.environ.get("BD_OUT", "/tmp/bd")
LEVELS = [-5, -4, -3, -2, -1, -0.2, 0.2, 1, 2, 3, 4, 5]


def fetch(url, timeout=40, tries=3):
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


def universe():
    out, marker, pre = [], "", "data/futures/um/daily/bookDepth/"
    for _ in range(20):
        raw = fetch(S3 + "?delimiter=/&prefix=" + pre + ("&marker=" + marker if marker else ""))
        if not raw:
            break
        txt = raw.decode()
        out += re.findall(r"<Prefix>" + pre + r"([A-Z0-9]+)/</Prefix>", txt)
        m = re.search(r"<NextMarker>([^<]+)</NextMarker>", txt)
        if "<IsTruncated>true" not in txt or not m:
            break
        marker = urllib.request.quote(m.group(1), safe="")
    return sorted({s for s in out if s.endswith("USDT")})


def day_hours(sym, d):
    z = fetch(BASE + "/%s/%s-bookDepth-%s.zip" % (sym, sym, d.isoformat()))
    if not z:
        return None
    try:
        zz = zipfile.ZipFile(io.BytesIO(z))
        df = pd.read_csv(io.BytesIO(zz.read(zz.namelist()[0])), usecols=["timestamp", "percentage", "notional"])
    except Exception:  # noqa: BLE001
        return None
    if df.empty:
        return None
    df["h"] = (pd.to_datetime(df.timestamp).values.astype("datetime64[s]").astype("int64") // 3600)
    g = df.groupby(["h", "percentage"]).notional.mean().unstack()
    g = g.reindex(columns=LEVELS)
    return g


def one(sym, days):
    with ThreadPoolExecutor(12) as ex:
        parts = [p for p in ex.map(lambda d: day_hours(sym, d), days) if p is not None]
    if len(parts) < 20:
        return sym, "few (%d)" % len(parts)
    g = pd.concat(parts).sort_index(); g = g[~g.index.duplicated()]
    np.savez_compressed(os.path.join(OUT, sym + ".npz"), t=g.index.values.astype(np.int32), d=g.values.astype(np.float32))
    return sym, "ok %d" % len(g)


def main():
    os.makedirs(OUT, exist_ok=True)
    a = sys.argv[1:] or ["ALL", "400"]
    ndays = int(a[1]) if len(a) > 1 else 400
    shard, nsh = int(os.environ.get("SHARD", "0")), int(os.environ.get("NSHARDS", "1"))
    budget = int(os.environ.get("BD_BUDGET", "17000"))
    syms = universe()
    if a[0] == "TEST":
        syms = [s for s in syms if s in ("BTCUSDT", "STRKUSDT", "CKBUSDT", "LIGHTUSDT")]
    mine = [s for i, s in enumerate(syms) if i % nsh == shard]
    end = date.today() - timedelta(days=2)
    days = [end - timedelta(days=i) for i in range(ndays)]
    print("universe", len(syms), "mine", len(mine), flush=True)
    t0, log = time.time(), {}
    def run(s):
        if time.time() - t0 > budget:
            return s, "budget"
        try:
            return one(s, days)
        except Exception as e:  # noqa: BLE001
            return s, "crash " + type(e).__name__ + " " + str(e)[:80]
    with ThreadPoolExecutor(3) as ex:
        for sym, st in ex.map(run, mine):
            log[sym] = st; print(sym, st, round(time.time() - t0), flush=True)
    with open(os.path.join(OUT, "_log.json"), "w") as f:
        json.dump({"finished": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "secs": round(time.time() - t0), "mode": a[0], "days": ndays, "mine": len(mine),
                   "ok": sum(1 for v in log.values() if v.startswith("ok")), "left": sum(1 for v in log.values() if v == "budget"),
                   "bad": {k: v for k, v in log.items() if not v.startswith("ok")}}, f)


if __name__ == "__main__":
    main()
