"""AT (research/HYPOTHESES.md 12.12.2026): стрічка угод ф'ючерсів Binance за розміром заявки, погодинно. Архів data.binance.vision (aggTrades).
Вихід /tmp/at/<SYM>.npz: h0 (перша година = unix/3600), A[годин × 32] float32: купівлі $ за 8 кошиками, продажі $ × 8, кількість заявок купівлі × 8, продажу × 8."""
import json, os, time, zipfile, urllib.request, urllib.error
from datetime import date, timedelta
import numpy as np
import pyarrow as pa, pyarrow.csv as pc

UA = {"User-Agent": "Mozilla/5.0 crypto-data"}; B = "https://data.binance.vision/data/futures/um"; OUT = "/tmp/at"; os.makedirs(OUT, exist_ok=True); T0 = time.time()
EDGES = np.array([1e2, 1e3, 3e3, 1e4, 3e4, 1e5, 3e5]); COLS = ["agg_trade_id", "price", "quantity", "first_trade_id", "last_trade_id", "transact_time", "is_buyer_maker"]


def months(spec):
    if ".." not in spec:
        return [x for x in spec.split(",") if x]
    a, b = spec.split(".."); y, m = int(a[:4]), int(a[5:]); out = []
    while "%04d-%02d" % (y, m) <= b:
        out.append("%04d-%02d" % (y, m)); m += 1
        if m == 13:
            y, m = y + 1, 1
    return out


def download(url, path, tries=4):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r, open(path, "wb") as f:
                while True:
                    b = r.read(1 << 22)
                    if not b:
                        break
                    f.write(b)
            return True
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return False
            time.sleep(3 + 3 * i)
        except Exception:  # noqa: BLE001
            time.sleep(3 + 3 * i)
    return False


def process(path, acc):
    """acc: {година: масив 32}. Заявка = сусідні рядки з однаковим часом і боком."""
    zz = zipfile.ZipFile(path); name = zz.namelist()[0]; rows = 0
    with zz.open(name) as f:
        skip = 0 if f.read(1).isdigit() else 1
    with zz.open(name) as f:
        rd = pc.open_csv(f, read_options=pc.ReadOptions(column_names=COLS, skip_rows=skip, block_size=32 << 20),
                         convert_options=pc.ConvertOptions(include_columns=["price", "quantity", "transact_time", "is_buyer_maker"],
                                                           column_types={"price": pa.float64(), "quantity": pa.float64(), "transact_time": pa.int64(), "is_buyer_maker": pa.bool_()}))
        for b in rd:
            if b.num_rows == 0:
                continue
            p = b.column("price").to_numpy(); q = b.column("quantity").to_numpy(); t = b.column("transact_time").to_numpy(); m = b.column("is_buyer_maker").to_numpy(zero_copy_only=False); rows += len(p)
            if t[0] > 10 ** 14:
                t = t // 1000
            usd = p * q; chg = np.flatnonzero(np.r_[True, (t[1:] != t[:-1]) | (m[1:] != m[:-1])]); ou = np.add.reduceat(usd, chg); hr = t[chg] // 3_600_000; sd = m[chg].astype(np.int64)
            bk = np.searchsorted(EDGES, ou, side="right"); lo = int(hr.min()); nh = int(hr.max()) - lo + 1; idx = (hr - lo) * 16 + sd * 8 + bk
            U = np.bincount(idx, weights=ou, minlength=nh * 16).reshape(nh, 16); N = np.bincount(idx, minlength=nh * 16).reshape(nh, 16)
            for k in np.flatnonzero(N.sum(1) > 0):
                a = acc.setdefault(lo + int(k), np.zeros(32)); a[:16] += U[k]; a[16:] += N[k]
    return rows


def main():
    k, n = (int(x) for x in os.environ.get("AT_SHARD", "0/1").split("/")); only = [x for x in os.environ.get("AT_SYMS", "").split(",") if x]
    if only and k != 0:
        return
    syms = only or json.load(open("research/replay/all_syms.json"))[k::n]; ms = months(os.environ.get("AT_MONTHS", "2024-11..2026-11")); d0 = os.environ.get("AT_DAILY", ""); today = date.fromtimestamp(time.time()); left = []
    for i, s in enumerate(syms):
        if time.time() - T0 > 19000:
            left.append(s); continue
        acc = {}; rows = 0; mb = 0; tmp = "/tmp/at_tmp.zip"; urls = ["%s/monthly/aggTrades/%s/%s-aggTrades-%s.zip" % (B, s, s, ym) for ym in ms]
        if d0:
            d = date.fromisoformat(d0)
            while d < today:
                urls.append("%s/daily/aggTrades/%s/%s-aggTrades-%s.zip" % (B, s, s, d.isoformat())); d += timedelta(days=1)
        for u in urls:
            if download(u, tmp):
                try:
                    mb += os.path.getsize(tmp) / 1e6; rows += process(tmp, acc)
                except Exception as e:  # noqa: BLE001
                    print("помилка", u.rsplit("/", 1)[-1], repr(e)[:120], flush=True)
        if acc:
            h0 = min(acc); A = np.zeros((max(acc) - h0 + 1, 32), np.float32)
            for h, a in acc.items():
                A[h - h0] = a
            np.savez_compressed("%s/%s.npz" % (OUT, s), h0=np.int64(h0), A=A)
        print("%d/%d %s: %.0f МБ, %.1f млн рядків, годин %d, %d с від старту" % (i + 1, len(syms), s, mb, rows / 1e6, len(acc), time.time() - T0), flush=True)
    if left:
        print("НЕ ВСТИГЛИ:", ",".join(left))


if __name__ == "__main__":
    main()
