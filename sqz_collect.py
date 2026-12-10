"""SQZ: секундні свічки з архіву угод Binance (aggTrades, ф'ючерси USDT-M) навколо подій research/replay/sqz_events.csv.
Для події (монета, година i) бере угоди з години i-1 до i+31 і пише <OUT>/<SYM>_<i>.npz:
sec — секунда UNIX (лише секунди з угодами), p[n,4] — відкриття/максимум/мінімум/закриття, v[n,2] — купівлі/продажі по ринку в $, n — кількість угод."""
import io, os, sys, time, urllib.error, urllib.request, zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
import numpy as np, pandas as pd

UA = {"User-Agent": "Mozilla/5.0 crypto-data"}
BASE = "https://data.binance.vision/data/futures/um/daily/aggTrades"
EV = os.environ.get("SQZ_EVENTS", "research/replay/sqz_events.csv")
OUT = os.environ.get("SQZ_OUT", "/tmp/sqz")
COLS = ["id", "price", "qty", "f", "l", "ts", "bm"]
SEC_H = int(os.environ.get("SQZ_SEC_H", "31"))      # скільки годин від години i зберігати посекундно; далі — хвилинні свічки (менший файл)
F32 = os.environ.get("SQZ_F32", "") == "1"


def fetch(url, timeout=120, tries=4):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            time.sleep(2 + 2 * i)
        except Exception:  # noqa: BLE001
            time.sleep(2 + 2 * i)
    return None


def day_seconds(sym, d, a, b, cut=None):
    z = fetch("%s/%s/%s-aggTrades-%s.zip" % (BASE, sym, sym, d))
    if not z:
        print("  нема файлу", sym, d, flush=True)
        return None
    zz = zipfile.ZipFile(io.BytesIO(z)); raw = zz.open(zz.namelist()[0])
    head = raw.peek(32)[:16] if hasattr(raw, "peek") else b"0"
    hdr = 0 if not head[:1].isdigit() else None
    parts = []
    for ch in pd.read_csv(raw, header=hdr, names=COLS, usecols=[1, 2, 5, 6], dtype={"bm": str}, chunksize=3_000_000):
        ch = ch[(ch.ts >= a * 1000) & (ch.ts < b * 1000)]
        if ch.empty:
            continue
        sec = (ch.ts.values // 1000).astype(np.int64); q = (ch.price * ch.qty).values; sell = ch.bm.str.lower().str.startswith("t").values
        if cut is not None:
            sec = np.where(sec >= cut, sec - sec % 60, sec)
        g = pd.DataFrame({"sec": sec, "p": ch.price.values, "bq": np.where(sell, 0.0, q), "sq": np.where(sell, q, 0.0), "n": 1})
        parts.append(g.groupby("sec", sort=True).agg(o=("p", "first"), h=("p", "max"), l=("p", "min"), c=("p", "last"), bq=("bq", "sum"), sq=("sq", "sum"), n=("n", "sum")))
    if not parts:
        return pd.DataFrame()
    g = pd.concat(parts)
    return g.groupby(level=0, sort=True).agg(o=("o", "first"), h=("h", "max"), l=("l", "min"), c=("c", "last"), bq=("bq", "sum"), sq=("sq", "sum"), n=("n", "sum"))


def one(row):
    sym, i = row.sym, int(row.t); fn = os.path.join(OUT, "%s_%d.npz" % (sym, i))
    if os.path.exists(fn):
        return
    a, b = (i - 1) * 3600, (i + 31) * 3600
    d0 = datetime.fromtimestamp(a, timezone.utc).date(); d1 = datetime.fromtimestamp(b - 1, timezone.utc).date()
    parts = []; d = d0
    while d <= d1:
        g = day_seconds(sym, d.isoformat(), a, b, (i + SEC_H) * 3600 if SEC_H < 31 else None)
        if g is not None and len(g):
            parts.append(g)
        d += timedelta(days=1)
    if not parts:
        print("  порожньо", sym, i, flush=True)
        return
    g = pd.concat(parts).sort_index()
    np.savez_compressed(fn, sec=g.index.values.astype(np.int64), p=g[["o", "h", "l", "c"]].values.astype(np.float32 if F32 else np.float64),
                        v=g[["bq", "sq"]].values.astype(np.float32), n=g.n.values.astype(np.int32))
    print("ok %s %d: %d секунд, %d угод" % (sym, i, len(g), int(g.n.sum())), flush=True)


def main():
    os.makedirs(OUT, exist_ok=True)
    E = pd.read_csv(EV)
    if os.environ.get("SQZ_SHARD"):
        k, n = map(int, os.environ["SQZ_SHARD"].split("/")); E = E.iloc[k::n]
    t0 = time.time()
    with ThreadPoolExecutor(int(os.environ.get("SQZ_THREADS", "4"))) as ex:
        list(ex.map(one, [r for r in E.itertuples()]))
    print("готово: %d файлів, %.0f с" % (len([f for f in os.listdir(OUT) if f.endswith(".npz")]), time.time() - t0))


if __name__ == "__main__":
    main()
