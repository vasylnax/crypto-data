"""Широка історія для перевірки фільтра: ВСІ ф'ючерсні USDT-монети Binance (і зняті з торгів), до 3 років.
Ціна — ф'ючерсні 1d-свічки з архіву; метрики позицій — щоденні архіви; фандинг — сума за день.
Пише data/bt3/<SYM>.json.gz. Уже зібрані монети пропускає (можна дозапускати)."""
import csv, gzip, io, json, os, re, sys, time, urllib.error, urllib.request, zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

UA = {"User-Agent": "Mozilla/5.0 crypto-data"}
ARC = "https://data.binance.vision/data/futures/um"
S3 = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
VIS = "https://data-api.binance.vision/api/v3"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "bt3")


def fetch(url, timeout=30, tries=3):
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
    out, marker = [], ""
    for _ in range(20):
        raw = fetch(S3 + "?delimiter=/&prefix=data/futures/um/daily/metrics/" + ("&marker=" + marker if marker else ""))
        if not raw:
            break
        txt = raw.decode()
        out += re.findall(r"<Prefix>data/futures/um/daily/metrics/([A-Z0-9]+)/</Prefix>", txt)
        m = re.search(r"<NextMarker>([^<]+)</NextMarker>", txt)
        if "<IsTruncated>true" not in txt or not m:
            break
        marker = urllib.request.quote(m.group(1), safe="")
    return sorted({s for s in out if s.endswith("USDT")})


def fl(x):
    try:
        return float(x)
    except Exception:  # noqa: BLE001
        return None


def metrics_day(sym, d):
    rows = csv_rows(fetch(ARC + "/daily/metrics/" + sym + "/" + sym + "-metrics-" + d.isoformat() + ".zip"))
    if not rows:
        return None
    last = rows[-1]
    if len(last) < 8:
        return None
    tk = [fl(r[7]) for r in rows if len(r) > 7 and fl(r[7])]
    return [d.toordinal() - 719163, fl(last[2]), fl(last[3]), fl(last[4]), fl(last[5]), fl(last[6]),
            round(sum(tk) / len(tk), 4) if tk else None]


def kl_rows(rows):
    out = []
    for r in rows:
        if len(r) < 11:
            continue
        ts = int(r[0])
        if ts > 10 ** 14:
            ts //= 1000
        out.append([ts // 86400000, float(r[1]), float(r[2]), float(r[3]), float(r[4]), round(float(r[7])),
                    round(2 * float(r[10]) - float(r[7]))])
    return out


def one(sym, days, months, cur_days):
    path = os.path.join(OUT, sym + ".json.gz")
    if os.path.exists(path):
        return sym, "skip"
    fk = []
    with ThreadPoolExecutor(8) as ex:
        for rows in ex.map(lambda ym: csv_rows(fetch(ARC + "/monthly/klines/" + sym + "/1d/" + sym + "-1d-" + ym + ".zip")), months):
            fk += kl_rows(rows)
        for rows in ex.map(lambda d: csv_rows(fetch(ARC + "/daily/klines/" + sym + "/1d/" + sym + "-1d-" + d.isoformat() + ".zip")), cur_days):
            fk += kl_rows(rows)
    fk = sorted({r[0]: r for r in fk}.values())
    if len(fk) < 60:
        return sym, "no klines (%d)" % len(fk)
    have = {r[0] for r in fk}
    need = [d for d in days if (d.toordinal() - 719163) in have]
    with ThreadPoolExecutor(16) as ex:
        met = [m for m in ex.map(lambda d: metrics_day(sym, d), need) if m]
    if len(met) < 30:
        return sym, "no metrics (%d)" % len(met)
    fund = {}
    with ThreadPoolExecutor(8) as ex:
        for rows in ex.map(lambda ym: csv_rows(fetch(ARC + "/monthly/fundingRate/" + sym + "/" + sym + "-fundingRate-" + ym + ".zip")), months):
            for r in rows:
                if len(r) > 2:
                    ts = int(r[0])
                    if ts > 10 ** 14:
                        ts //= 1000
                    a = fund.setdefault(ts // 86400000, [0.0, 0])
                    a[0] += float(r[2]); a[1] += 1
    spot = []
    raw = fetch(VIS + "/klines?symbol=" + sym + "&interval=1d&limit=1000", tries=1)
    if raw:
        try:
            spot = [[k[0] // 86400000, float(k[4]), round(float(k[7])), round(2 * float(k[10]) - float(k[7]))] for k in json.loads(raw)]
        except Exception:  # noqa: BLE001
            spot = []
    with gzip.open(path, "wt") as f:
        json.dump({"s": sym, "fk": fk, "met": sorted(met), "fund": sorted([k, round(v[0], 8), v[1]] for k, v in fund.items()),
                   "spot": spot}, f, separators=(",", ":"))
    return sym, "ok %d/%d" % (len(fk), len(met))


def main():
    os.makedirs(OUT, exist_ok=True)
    args = sys.argv[1:] or ["ALL", "1100"]
    ndays = int(args[1]) if len(args) > 1 else 1100
    budget = int(os.environ.get("BT_BUDGET", "9000"))
    syms = universe()
    src = "s3"
    if len(syms) < 50:
        src = "fallback-spot"
        raw = fetch(VIS + "/exchangeInfo")
        syms = sorted(s["symbol"] for s in json.loads(raw)["symbols"] if s["symbol"].endswith("USDT")) if raw else []
    if args[0] == "TEST":
        syms = [s for s in syms if s in ("BTCUSDT", "ETHUSDT")] + syms[:4]
    print("universe", src, len(syms), flush=True)
    end = date.today() - timedelta(days=1)
    days = [end - timedelta(days=i) for i in range(ndays)]
    first_cur = end.replace(day=1)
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
    with ThreadPoolExecutor(5) as ex:
        for sym, st in ex.map(run, syms):
            log[sym] = st
            print(sym, st, round(time.time() - t0), flush=True)
    with open(os.path.join(OUT, "_log.json"), "w") as f:
        json.dump({"finished": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "secs": round(time.time() - t0), "src": src,
                   "universe": len(syms), "ok": sum(1 for v in log.values() if v.startswith("ok") or v == "skip"),
                   "left": sum(1 for v in log.values() if v == "budget"),
                   "bad": {k: v for k, v in log.items() if not (v.startswith("ok") or v == "skip")}}, f)


if __name__ == "__main__":
    main()
