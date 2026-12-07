"""Історія для перевірки сигналів (рік): спот 1d з taker-buy, ф'ючерсні метрики Binance (щоденні архіви),
фандинг і ф'ючерсні 1d-свічки (місячні архіви). Пише data/bt/<SYM>.json."""
import csv
import io
import json
import os
import sys
import time
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

UA = {"User-Agent": "Mozilla/5.0 crypto-data"}
VIS = "https://data-api.binance.vision/api/v3"
ARC = "https://data.binance.vision/data/futures/um"
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "bt")
DAYS = int(os.environ.get("BT_DAYS", "380"))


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


def spot_daily(sym):
    raw = fetch(VIS + "/klines?symbol=" + sym + "&interval=1d&limit=1000")
    if not raw:
        return []
    kl = json.loads(raw)
    return [[k[0] // 86400000, float(k[1]), float(k[2]), float(k[3]), float(k[4]), round(float(k[7])),
             round(2 * float(k[10]) - float(k[7])), int(k[8])] for k in kl][-DAYS - 60:]


def metrics_day(sym, d):
    rows = csv_rows(fetch(ARC + "/daily/metrics/" + sym + "/" + sym + "-metrics-" + d.isoformat() + ".zip"))
    if not rows:
        return None
    def f(x):
        try:
            return float(x)
        except Exception:  # noqa: BLE001
            return None
    last = rows[-1]
    tk = [f(r[7]) for r in rows if len(r) > 7 and f(r[7])]
    return [d.toordinal() - 719163, f(last[2]), f(last[3]), f(last[4]), f(last[5]), f(last[6]),
            round(sum(tk) / len(tk), 4) if tk else None]


def monthly(sym, kind, months):
    out = []
    for ym in months:
        if kind == "funding":
            rows = csv_rows(fetch(ARC + "/monthly/fundingRate/" + sym + "/" + sym + "-fundingRate-" + ym + ".zip"))
            out += [[int(r[0]) // 1000, float(r[2])] for r in rows if len(r) > 2]
        else:
            rows = csv_rows(fetch(ARC + "/monthly/klines/" + sym + "/1d/" + sym + "-1d-" + ym + ".zip"))
            out += [[int(r[0]) // 86400000, float(r[4]), round(float(r[7]))] for r in rows if len(r) > 7]
    return out


def one(sym, days, months):
    path = os.path.join(OUT, sym + ".json")
    sp = spot_daily(sym)
    if not sp:
        return sym, "no spot"
    with ThreadPoolExecutor(16) as ex:
        met = [m for m in ex.map(lambda d: metrics_day(sym, d), days) if m]
    if len(met) < 30:
        return sym, "no futures metrics (%d)" % len(met)
    fund = monthly(sym, "funding", months)
    fk = monthly(sym, "fkl", months)
    with open(path, "w") as f:
        json.dump({"s": sym, "spot": sp, "met": met, "fund": fund, "fk": fk}, f, separators=(",", ":"))
    return sym, "ok %d/%d" % (len(sp), len(met))


def main():
    os.makedirs(OUT, exist_ok=True)
    syms = sys.argv[1:]
    if not syms or syms == ["AUTO"]:
        s = set()
        for fn in ("accum30_scan.json", "accum90_scan.json"):
            try:
                s |= {r["s"] for r in json.load(open(os.path.join(OUT, "..", fn)))["rows"]}
            except Exception:  # noqa: BLE001
                pass
        syms = sorted(s) + ["BTCUSDT"]
    end = date.today() - timedelta(days=1)
    days = [end - timedelta(days=i) for i in range(DAYS)]
    months = sorted({(end - timedelta(days=i)).strftime("%Y-%m") for i in range(0, DAYS, 20)})[:-1]
    t0, log = time.time(), {}
    with ThreadPoolExecutor(4) as ex:
        for sym, st in ex.map(lambda s: one(s, days, months), syms):
            log[sym] = st
            print(sym, st, round(time.time() - t0), flush=True)
    with open(os.path.join(OUT, "_log.json"), "w") as f:
        json.dump({"finished": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "secs": round(time.time() - t0),
                   "log": log}, f)


if __name__ == "__main__":
    main()
