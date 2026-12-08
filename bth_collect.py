"""Погодинна історія для перевірки коротких сигналів (сквізи, зливи, рівні): усі USDT-ф'ючерси Binance.
На годину: ф'ючерсна свічка (o,h,l,c,обсяг,чисті покупки по ринку), OI, топи (акаунти/позиції), натовп, taker-ratio,
спот (ціна, обсяг, чисті покупки), фандинг по подіях. Пише <OUT>/<SYM>.npz (float32)."""
import csv, io, json, os, re, sys, time, urllib.error, urllib.request, zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
import numpy as np

UA = {"User-Agent": "Mozilla/5.0 crypto-data"}
FUT = "https://data.binance.vision/data/futures/um"
SPOT = "https://data.binance.vision/data/spot"
S3 = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
OUT = os.environ.get("BTH_OUT", "/tmp/bth")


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


def csv_rows(zbytes):
    if not zbytes:
        return []
    try:
        z = zipfile.ZipFile(io.BytesIO(zbytes))
        txt = z.read(z.namelist()[0]).decode()
    except Exception:  # noqa: BLE001
        return []
    rows = list(csv.reader(io.StringIO(txt)))
    if rows and not rows[0][0][:1].isdigit():
        rows = rows[1:]
    return rows


def universe():
    out, marker, pre = [], "", "data/futures/um/daily/metrics/"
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


def fl(x):
    try:
        return float(x)
    except Exception:  # noqa: BLE001
        return float("nan")


def klines(base, sym, months, cur_days, ex):
    out = {}
    jobs = [base + "/monthly/klines/" + sym + "/1h/" + sym + "-1h-" + ym + ".zip" for ym in months]
    jobs += [base + "/daily/klines/" + sym + "/1h/" + sym + "-1h-" + d.isoformat() + ".zip" for d in cur_days]
    for rows in ex.map(lambda u: csv_rows(fetch(u)), jobs):
        for r in rows:
            if len(r) < 11:
                continue
            ts = int(r[0])
            if ts > 10 ** 14:
                ts //= 1000
            qv = float(r[7])
            out[ts // 3600000] = (float(r[1]), float(r[2]), float(r[3]), float(r[4]), qv, 2 * float(r[10]) - qv)
    return out


def metrics_day(sym, d):
    rows = csv_rows(fetch(FUT + "/daily/metrics/" + sym + "/" + sym + "-metrics-" + d.isoformat() + ".zip"))
    out = {}
    base = (d.toordinal() - 719163) * 24
    for r in rows:
        if len(r) < 8 or len(r[0]) < 13:
            continue
        try:
            h = int(r[0][11:13])
        except ValueError:
            continue
        out[base + h] = (fl(r[2]), fl(r[4]), fl(r[5]), fl(r[6]), fl(r[7]))   # останній рядок години перезаписує
    return out


def one(sym, days, months, cur_days):
    with ThreadPoolExecutor(16) as ex:
        fk = klines(FUT, sym, months, cur_days, ex)
        if len(fk) < 24 * 20:
            return sym, "no klines (%d)" % len(fk)
        hours = sorted(fk)
        have_days = {h // 24 for h in hours}
        met = {}
        for part in ex.map(lambda d: metrics_day(sym, d), [d for d in days if (d.toordinal() - 719163) in have_days]):
            met.update(part)
        if len(met) < 24 * 10:
            return sym, "no metrics (%d)" % len(met)
        sk = klines(SPOT, sym, months, cur_days, ex)
        fund = []
        for rows in ex.map(lambda ym: csv_rows(fetch(FUT + "/monthly/fundingRate/" + sym + "/" + sym + "-fundingRate-" + ym + ".zip")), months):
            for r in rows:
                if len(r) > 2:
                    ts = int(r[0])
                    if ts > 10 ** 14:
                        ts //= 1000
                    fund.append((ts // 3600000, float(r[2])))
    nan5 = (np.nan,) * 5; nan3 = (np.nan,) * 3
    k = np.array([fk[h] for h in hours], dtype=np.float32)
    m = np.array([met.get(h, nan5) for h in hours], dtype=np.float32)
    s = np.array([(sk[h][3], sk[h][4], sk[h][5]) if h in sk else nan3 for h in hours], dtype=np.float32)
    np.savez_compressed(os.path.join(OUT, sym + ".npz"), t=np.array(hours, dtype=np.int32), k=k, m=m, s=s,
                        f=np.array(sorted(fund), dtype=np.float64).reshape(-1, 2))
    return sym, "ok %d/%d/%d" % (len(hours), int(np.isfinite(m[:, 0]).sum()), int(np.isfinite(s[:, 0]).sum()))


def main():
    os.makedirs(OUT, exist_ok=True)
    a = sys.argv[1:] or ["ALL", "400"]
    ndays = int(a[1]) if len(a) > 1 else 400
    budget = int(os.environ.get("BT_BUDGET", "12000"))
    syms = universe()
    if a[0] == "TEST":
        syms = [s for s in syms if s in ("BTCUSDT", "CKBUSDT", "INITUSDT", "NIGHTUSDT")]
    print("universe", len(syms), flush=True)
    skip = int(a[2]) if len(a) > 2 else 0                      # зсув у минуле, днів (для перевірки на старішому періоді)
    end = date.today() - timedelta(days=1 + skip)
    days = [end - timedelta(days=i) for i in range(ndays)]
    first_cur = (date.today() - timedelta(days=1)).replace(day=1)
    months = sorted({d.strftime("%Y-%m") for d in days if d < first_cur})
    cur_days = [d for d in days if d >= first_cur]
    t0, log = time.time(), {}
    def run(s):
        if time.time() - t0 > budget:
            return s, "budget"
        try:
            return one(s, days, months, cur_days)
        except Exception as e:  # noqa: BLE001
            return s, "crash " + type(e).__name__ + " " + str(e)[:80]
    with ThreadPoolExecutor(6) as ex:
        for sym, st in ex.map(run, syms):
            log[sym] = st
            print(sym, st, round(time.time() - t0), flush=True)
    with open(os.path.join(OUT, "_log.json"), "w") as f:
        json.dump({"finished": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "secs": round(time.time() - t0), "mode": a[0], "days": ndays,
                   "universe": len(syms), "ok": sum(1 for v in log.values() if v.startswith("ok")),
                   "left": sum(1 for v in log.values() if v == "budget"),
                   "bad": {k: v for k, v in log.items() if not v.startswith("ok")}}, f)


if __name__ == "__main__":
    main()
