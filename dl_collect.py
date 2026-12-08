"""Зняті з торгів USDT-ф'ючерси Binance: останні ~90 днів годинних свічок перед зняттям. Вихід /tmp/dl/<SYM>.json.gz (гілка bt-delist)."""
import gzip, json, os, re, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from bth_collect import fetch, csv_rows, S3, FUT

OUT = "/tmp/dl"; os.makedirs(OUT, exist_ok=True)


def ls(prefix, pat):
    out, marker = [], ""
    for _ in range(30):
        raw = fetch(S3 + "?delimiter=/&prefix=" + prefix + ("&marker=" + marker if marker else ""))
        if not raw:
            break
        txt = raw.decode(); out += re.findall(pat, txt)
        m = re.search(r"<NextMarker>([^<]+)</NextMarker>", txt)
        if "<IsTruncated>true" not in txt or not m:
            break
        marker = urllib.request.quote(m.group(1), safe="")
    return out


def one(sym):
    months = sorted(set(ls("data/futures/um/monthly/klines/%s/1h/" % sym, sym + r"-1h-(\d{4}-\d{2})\.zip<")))
    if not months:
        return sym, None
    last = months[-1]
    if last >= "2026-10":
        return sym, "live"
    rows = []
    for m in months[-3:]:
        rows += csv_rows(fetch("%s/monthly/klines/%s/1h/%s-1h-%s.zip" % (FUT, sym, sym, m)))
    y, mo = map(int, last.split("-")); d = date(y + (mo == 12), mo % 12 + 1, 1); miss = 0
    for _ in range(62):
        r = csv_rows(fetch("%s/daily/klines/%s/1h/%s-1h-%s.zip" % (FUT, sym, sym, d.isoformat()), tries=2))
        if r:
            rows += r; miss = 0
        else:
            miss += 1
            if miss >= 3:
                break
        d += timedelta(days=1)
    k = {}
    for x in rows:
        try:
            t = int(x[0]); t = t // 1000 if t > 10 ** 14 else t
            k[t // 3600_000] = [float(x[1]), float(x[2]), float(x[3]), float(x[4]), float(x[7])]
        except Exception:  # noqa: BLE001
            pass
    ks = sorted(k)
    with gzip.open("%s/%s.json.gz" % (OUT, sym), "wt") as f:
        json.dump({"s": sym, "first_month": months[0], "last_month": last, "t": ks, "k": [k[t] for t in ks]}, f, separators=(",", ":"))
    return sym, len(ks)


if __name__ == "__main__":
    syms = sorted({s for s in ls("data/futures/um/monthly/klines/", r"<Prefix>data/futures/um/monthly/klines/([A-Z0-9]+)/</Prefix>") if s.endswith("USDT")})
    print("символів", len(syms), flush=True); log = {}
    with ThreadPoolExecutor(8) as ex:
        for s, r in ex.map(one, syms):
            log[s] = r
            if r not in (None, "live"):
                print(s, r, flush=True)
    json.dump({"finished": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "delisted": sum(1 for v in log.values() if isinstance(v, int)), "log": log}, open(OUT + "/_log.json", "w"))
