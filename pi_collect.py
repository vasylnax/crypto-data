"""PI (HYPOTHESES.md 11.12.2026): стрибки індексу премії (1 хв) і OI (5 хв) -> рух ціни далі. Архів data.binance.vision, монети з research/replay/pi_syms.json.
Пише лише події та контрольні хвилини з результатами: /tmp/pi/ev_<shard>.csv. PI_SHARD=k/n."""
import io, json, os, time, urllib.error, urllib.request, zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
import numpy as np, pandas as pd

UA = {"User-Agent": "Mozilla/5.0 crypto-data"}; B = "https://data.binance.vision/data/futures/um"; OUT = "/tmp/pi"; os.makedirs(OUT, exist_ok=True)
_F, _T = os.environ.get("PI_FROM", "2026-06"), os.environ.get("PI_TO", "2026-11")                 # період: місяці включно
MONTHS = [str(x) for x in pd.period_range(_F, _T, freq="M")]; D0 = date(int(_F[:4]), int(_F[5:]), 1); D1 = (pd.Period(_T, freq="M").end_time).date(); HZ = (5, 15, 60, 240); PATHS = []


def fetch(url, tries=4):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=90) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            time.sleep(2 + 2 * i)
        except Exception:  # noqa: BLE001
            time.sleep(2 + 2 * i)
    return None


def kl(kind, sym, ym):
    z = fetch("%s/monthly/%s/%s/1m/%s-1m-%s.zip" % (B, kind, sym, sym, ym))
    if not z:
        return None
    zz = zipfile.ZipFile(io.BytesIO(z)); df = pd.read_csv(io.BytesIO(zz.read(zz.namelist()[0])), header=None, low_memory=False)
    if not str(df.iloc[0, 0]).isdigit():
        df = df.iloc[1:]
    t = df[0].astype("int64").values; t = np.where(t > 10 ** 14, t // 1000, t) // 60000
    return pd.DataFrame({"o": df[1].astype(float).values, "h": df[2].astype(float).values, "l": df[3].astype(float).values, "c": df[4].astype(float).values}, index=t)


def metrics(sym, d):
    z = fetch("%s/daily/metrics/%s/%s-metrics-%s.zip" % (B, sym, sym, d.isoformat()))
    if not z:
        return None
    zz = zipfile.ZipFile(io.BytesIO(z)); df = pd.read_csv(io.BytesIO(zz.read(zz.namelist()[0])))
    return pd.Series(df.sum_open_interest.astype(float).values, index=pd.to_datetime(df.create_time).values.astype("datetime64[s]").astype("int64") // 60)


def one(sym):
    with ThreadPoolExecutor(6) as ex:
        P = [x for x in ex.map(lambda m: kl("premiumIndexKlines", sym, m), MONTHS) if x is not None]; K = [x for x in ex.map(lambda m: kl("klines", sym, m), MONTHS) if x is not None]
        days = [D0 + timedelta(n) for n in range((D1 - D0).days + 1)]; M = [x for x in ex.map(lambda d: metrics(sym, d), days) if x is not None]
    if not P or not K:
        return []
    k = pd.concat(K); k = k[~k.index.duplicated()].sort_index(); ix = np.arange(k.index.min(), k.index.max() + 1); k = k.reindex(ix)
    p = pd.concat(P)["c"]; p = p[~p.index.duplicated()].reindex(ix); c = k.c.values; o = k.o.values; n = len(ix)
    fw = {}
    for hz in HZ:
        a = np.full(n, np.nan); a[:n - hz - 1] = c[hz + 1:] / o[1:n - hz] - 1; fw[hz] = a           # від відкриття наступної хвилини до закриття через hz хв
    r5 = np.full(n, np.nan); r5[5:] = c[5:] / c[:-5] - 1; r60 = np.full(n, np.nan); r60[60:] = c[60:] / c[:-60] - 1
    rows = []; pv = p.values; d5 = np.full(n, np.nan); d5[5:] = pv[5:] - pv[:-5]
    sd = pd.Series(d5).rolling(1440, min_periods=600).std().shift(1).values
    with np.errstate(all="ignore"):
        z = d5 / sd
    last = -10 ** 9
    for i in np.flatnonzero((np.abs(d5) >= 0.0015) & (np.abs(z) >= 6)):
        if i - last < 60 or not np.isfinite(fw[240][i]):
            continue
        last = i; rows.append(("P", sym, int(ix[i]), d5[i], z[i], pv[i], r5[i], r60[i]) + tuple(fw[hz][i] for hz in HZ))
    if M:
        oi = pd.concat(M); oi = oi[~oi.index.duplicated()].sort_index(); t5 = oi.index.values; v = oi.values; last = -10 ** 9
        with np.errstate(all="ignore"):
            do = np.r_[np.nan, v[1:] / v[:-1] - 1]; gap = np.r_[99, np.diff(t5)]
        for j in np.flatnonzero((np.abs(do) >= 0.03) & (gap <= 6)):
            i = int(t5[j] - ix[0]) + 1                                    # метрика публікується з затримкою: вхід не раніше наступної хвилини після позначки часу
            if i < 60 or i >= n or i - last < 60 or not np.isfinite(fw[240][i]):
                continue
            last = i; rows.append(("O", sym, int(ix[i]), do[j], np.nan, pv[i] if np.isfinite(pv[i]) else np.nan, r5[i], r60[i]) + tuple(fw[hz][i] for hz in HZ))
            e = o[i + 1]; w = k.iloc[i + 1:i + 242][["h", "l", "c"]].values / e - 1                    # хвилинний шлях 240 хв від входу (для перевірки виходів)
            if len(w) == 241:
                PATHS.append((sym, int(ix[i]), w.astype(np.float32)))
    for i in range(1500, n - 300, 241):                                   # контроль: кожна 241-ша хвилина
        if np.isfinite(fw[240][i]):
            rows.append(("C", sym, int(ix[i]), np.nan, np.nan, pv[i], r5[i], r60[i]) + tuple(fw[hz][i] for hz in HZ))
    return rows


def main():
    syms = json.load(open("research/replay/pi_syms.json")); k, nsh = (int(x) for x in os.environ.get("PI_SHARD", "0/1").split("/")); syms = [s for i, s in enumerate(syms) if i % nsh == k]; R = []; t0 = time.time()
    for n, s in enumerate(syms):
        try:
            r = one(s)
        except Exception as e:  # noqa: BLE001
            print(s, "ERR", type(e).__name__, str(e)[:100], flush=True); r = []
        R += r; print(n + 1, len(syms), s, "подій", sum(1 for x in r if x[0] != "C"), "усього рядків", len(R), round(time.time() - t0), "с", flush=True)
        if n % 10 == 9:
            pd.DataFrame(R, columns=["kind", "s", "t", "d", "z", "prem", "r5", "r60"] + ["f%d" % h for h in HZ]).to_csv("%s/ev_%d.csv" % (OUT, k), index=False)
    pd.DataFrame(R, columns=["kind", "s", "t", "d", "z", "prem", "r5", "r60"] + ["f%d" % h for h in HZ]).to_csv("%s/ev_%d.csv" % (OUT, k), index=False)
    if PATHS:
        np.savez_compressed("%s/paths_%d.npz" % (OUT, k), s=np.array([x[0] for x in PATHS]), t=np.array([x[1] for x in PATHS]), w=np.stack([x[2] for x in PATHS]))


if __name__ == "__main__":
    main()
