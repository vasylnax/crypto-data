"""Усі угоди ф'ючерсів Binance (aggTrades) за потрібні дні, згорнуті до секунд. План: research/tick_plan.json [{sym, days: [...]}].
Вихід: /tmp/tick/<SYM>_<день>.npz (sec, px, buy, sell, maxb, maxs, n) → гілка bt-tick. Уже зібране пропускає."""
import io, json, os, time, urllib.error, urllib.request, zipfile
from concurrent.futures import ThreadPoolExecutor
import numpy as np
import pandas as pd

UA = {"User-Agent": "Mozilla/5.0 crypto-data"}
ARC = "https://data.binance.vision/data/futures/um/daily/aggTrades/%s/%s-aggTrades-%s.zip"
OUT = "/tmp/tick"


def fetch(url, tries=3):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            time.sleep(2 + i)
        except Exception:  # noqa: BLE001
            time.sleep(2 + i)
    return None


def one(job):
    sym, day = job; path = os.path.join(OUT, "%s_%s.npz" % (sym, day))
    if os.path.exists(path):
        return sym, day, "є"
    raw = fetch(ARC % (sym, sym, day))
    if not raw:
        return sym, day, "немає файла"
    z = zipfile.ZipFile(io.BytesIO(raw)); f = z.open(z.namelist()[0]); head = f.readline().decode(); f.seek(0)
    df = pd.read_csv(f, header=0 if "price" in head else None)
    df = df.iloc[:, [1, 2, 5, 6]]; df.columns = ["p", "q", "t", "m"]
    m = df.m.astype(str).str.lower().eq("true").values; usd = (df.p * df.q).values; sec = (df.t.values // 1000).astype(np.int64)
    g = pd.DataFrame({"sec": sec, "px": df.p.values, "buy": np.where(m, 0, usd), "sell": np.where(m, usd, 0)})
    a = g.groupby("sec").agg(px=("px", "last"), buy=("buy", "sum"), sell=("sell", "sum"), maxb=("buy", "max"), maxs=("sell", "max"), n=("px", "size"))
    np.savez_compressed(path, sec=a.index.values.astype(np.int64), px=a.px.values, buy=a.buy.values.astype(np.float32), sell=a.sell.values.astype(np.float32),
                        maxb=a.maxb.values.astype(np.float32), maxs=a.maxs.values.astype(np.float32), n=a.n.values.astype(np.int32))
    return sym, day, "%d угод, %d секунд" % (len(df), len(a))


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    plan = json.load(open("research/tick_plan.json")); jobs = sorted({(p["sym"], d) for p in plan for d in p["days"]})
    with ThreadPoolExecutor(4) as ex:
        for k, r in enumerate(ex.map(one, jobs)):
            print(k, *r, flush=True)
