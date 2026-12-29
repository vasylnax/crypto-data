"""UPS (HYPOTHESES.md, 29.12.2026): посекундний профіль руху ф'ючерса Binance на новинах — потік угод (aggTrades) довкола подій
із research/ups_events.json (UP — стрибок перед лістингом на Upbit, DL — оголошення про зняття ф'ючерса).
Запуск лише з GitHub Actions (data.binance.vision доступний звідти). Ключів не потребує. Вихід: /tmp/ups/sec.json.gz."""
import csv, gzip, io, json, os, sys, tempfile, time, urllib.error, urllib.request, zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

OUT = "/tmp/ups"; os.makedirs(OUT, exist_ok=True)
FUT = "https://data.binance.vision/data/futures/um/daily/aggTrades/%s/%s-aggTrades-%s.zip"
PRE_MS, POST_MS, STEP = 120_000, 1_860_000, 100


def fetch(sym, day):
    u = FUT % (sym, sym, day)
    for a in range(4):
        try:
            f = tempfile.NamedTemporaryFile(delete=False, dir=OUT, suffix=".zip")
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "crypto-data research"}), timeout=120) as r:
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    f.write(b)
            f.close(); return f.name
        except urllib.error.HTTPError as e:
            f.close(); os.unlink(f.name)
            if e.code == 404:
                return None
            time.sleep(3 * (a + 1))
        except Exception:
            f.close(); os.unlink(f.name); time.sleep(3 * (a + 1))
    return None


def one(e):
    T = e["T"]; lo, hi = T - PRE_MS, T + POST_MS; B = {}; n = 0; used = None
    days = sorted({datetime.fromtimestamp(x / 1000, timezone.utc).strftime("%Y-%m-%d") for x in (lo, hi)})
    for d in days:
        fn = None
        for sym in ([used] if used else [e["s"]] + e.get("alt", [])):
            fn = fetch(sym, d)
            if fn:
                used = sym; break
        if not fn:
            continue
        try:
            with zipfile.ZipFile(fn) as z, z.open(z.namelist()[0]) as raw:
                for row in csv.reader(io.TextIOWrapper(raw, "utf-8")):
                    try:
                        ts = int(row[5])
                    except (ValueError, IndexError):
                        continue
                    if ts < lo:
                        continue
                    if ts > hi:
                        break
                    p = float(row[1]); q = p * float(row[2]); k = (ts - lo) // STEP; n += 1
                    b = B.get(k)
                    if b is None:
                        B[k] = [p, p, p, q]
                    else:
                        b[0] = p; b[1] = max(b[1], p); b[2] = min(b[2], p); b[3] += q
        except Exception as ex:
            print("помилка", e["s"], d, repr(ex)[:120], flush=True)
        finally:
            os.unlink(fn)
    ks = sorted(B)
    return dict(e, sym=used, n=n, i=ks, p=[B[k][0] for k in ks], h=[B[k][1] for k in ks], l=[B[k][2] for k in ks], q=[round(B[k][3], 1) for k in ks])


def main():
    ev = json.load(open(os.environ.get("UPS_EVENTS", "research/ups_events.json"))); t0 = time.time(); res = []
    with ThreadPoolExecutor(6) as ex:
        for j, r in enumerate(ex.map(one, ev)):
            res.append(r)
            if j % 20 == 0:
                print(j, r["k"], r.get("sym") or r["s"], r["n"], "%d с" % (time.time() - t0), flush=True)
    ok = sum(1 for r in res if r["n"] > 0); print("подій %d, з угодами %d, %d с" % (len(res), ok, time.time() - t0))
    if ok:
        json.dump({"pre_ms": PRE_MS, "post_ms": POST_MS, "step": STEP, "ev": res}, gzip.open(OUT + "/sec.json.gz", "wt"))
        for f in os.listdir(OUT):
            if f.endswith(".zip"):
                os.unlink(os.path.join(OUT, f))


if __name__ == "__main__":
    main()
