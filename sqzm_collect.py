"""SQZ4: 5-хвилинні метрики ф'ючерсів Binance (архів metrics: OI, перекоси лонг/шорт) навколо подій сквізів.
Для події (монета, година i) бере рядки з години i-25 до i+31 і пише <OUT>/<SYM>_<i>.csv."""
import io, os, time, urllib.error, urllib.request, zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
import pandas as pd

UA = {"User-Agent": "Mozilla/5.0 crypto-data"}
BASE = "https://data.binance.vision/data/futures/um/daily/metrics"
EVS = os.environ.get("SQZM_EVENTS", "research/replay/sqz_events.csv,research/replay/sqz2_events.csv").split(",")
OUT = os.environ.get("SQZM_OUT", "/tmp/sqzm")


def fetch(url, timeout=60, tries=4):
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


def one(row):
    sym, i = row.sym, int(row.t); fn = os.path.join(OUT, "%s_%d.csv" % (sym, i))
    if os.path.exists(fn):
        return
    a, b = (i - 25) * 3600, (i + 31) * 3600
    d = datetime.fromtimestamp(a, timezone.utc).date(); d1 = datetime.fromtimestamp(b - 1, timezone.utc).date(); parts = []
    while d <= d1:
        z = fetch("%s/%s/%s-metrics-%s.zip" % (BASE, sym, sym, d.isoformat()))
        if z:
            try:
                zz = zipfile.ZipFile(io.BytesIO(z)); df = pd.read_csv(io.BytesIO(zz.read(zz.namelist()[0])))
                df["ts"] = pd.to_datetime(df.create_time).values.astype("datetime64[s]").astype("int64")
                parts.append(df[(df.ts >= a) & (df.ts < b)])
            except Exception as e:  # noqa: BLE001
                print("  помилка", sym, d, e, flush=True)
        else:
            print("  нема файлу", sym, d, flush=True)
        d += timedelta(days=1)
    if parts:
        g = pd.concat(parts).drop(columns=["symbol", "create_time"], errors="ignore").sort_values("ts")
        g.to_csv(fn, index=False)
        print("ok %s %d: %d рядків" % (sym, i, len(g)), flush=True)


def main():
    os.makedirs(OUT, exist_ok=True)
    E = pd.concat([pd.read_csv(f) for f in EVS])
    if os.environ.get("SQZ_SHARD"):
        k, n = map(int, os.environ["SQZ_SHARD"].split("/")); E = E.iloc[k::n]
    with ThreadPoolExecutor(6) as ex:
        list(ex.map(one, list(E.itertuples())))
    print("готово: %d файлів" % len([f for f in os.listdir(OUT) if f.endswith(".csv")]))


if __name__ == "__main__":
    main()
