"""П'ятихвилинні свічки ф'ючерсів Binance з архіву data.binance.vision для монет із п'ятихвилинними даними DEX (перевірка DEXM, research/HYPOTHESES.md 11.12.2026).
Вихід /tmp/k5/k5_<shard>.npz: для кожної монети <sym>__t0 (індекс першої п'ятихвилинки = unix/300), <sym>__c (закриття), <sym>__q (обсяг у USDT) на суцільній сітці."""
import io, json, os, time, zipfile, urllib.request, urllib.error
from datetime import date, timedelta
import numpy as np

UA = {"User-Agent": "Mozilla/5.0 crypto-data"}; B = "https://data.binance.vision/data/futures/um"; OUT = "/tmp/k5"; os.makedirs(OUT, exist_ok=True)
MONTHS = os.environ.get("K5_MONTHS", "2026-05,2026-06,2026-07,2026-08,2026-09,2026-10,2026-11").split(","); D0 = date(2026, 12, 1)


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


def rows(z):
    zz = zipfile.ZipFile(io.BytesIO(z)); out = []
    for ln in zz.read(zz.namelist()[0]).decode().splitlines():
        p = ln.split(",")
        if p[0].isdigit():
            t = int(p[0]); t = t // 1000 if t > 10 ** 14 else t
            out.append((t // 300000, float(p[4]), float(p[7])))
    return out


def main():
    k, n = (int(x) for x in os.environ.get("K5_SHARD", "0/1").split("/")); syms = [x for x in os.environ.get("K5_SYMS", "").split(",") if x] or json.load(open("research/replay/dexm_syms.json"))[k::n]; res = {}; today = date.fromtimestamp(time.time())
    for i, s in enumerate(syms):
        R = []
        for ym in MONTHS:
            z = fetch("%s/monthly/klines/%s/5m/%s-5m-%s.zip" % (B, s, s, ym))
            if z:
                R += rows(z)
        d = D0
        while d < today:
            z = fetch("%s/daily/klines/%s/5m/%s-5m-%s.zip" % (B, s, s, d.isoformat()))
            if z:
                R += rows(z)
            d += timedelta(days=1)
        if R:
            R.sort(); t0, t1 = R[0][0], R[-1][0]; c = np.full(t1 - t0 + 1, np.nan, np.float32); q = np.zeros(t1 - t0 + 1, np.float32)
            for t, cc, qq in R:
                c[t - t0] = cc; q[t - t0] = qq
            res[s + "__t0"] = np.int64(t0); res[s + "__c"] = c; res[s + "__q"] = q
        if i % 10 == 9:
            print(i + 1, "із", len(syms), "монет із даними", len(res) // 3, flush=True)
    np.savez_compressed("%s/k5_%d.npz" % (OUT, k), **res); print("готово:", len(res) // 3, "монет")


if __name__ == "__main__":
    main()
