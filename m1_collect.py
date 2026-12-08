"""Хвилинні свічки навколо обвалів парабол (research/collapse_events.json): доба до події і 4 доби після. Вихід /tmp/m1/<SYM>_<t>.json.gz (гілка bt-m1)."""
import gzip, json, os, time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from bth_collect import fetch, csv_rows, FUT

OUT = "/tmp/m1"; os.makedirs(OUT, exist_ok=True)


def one(ev):
    s, t = ev["s"], ev["t"]; d0 = date.fromordinal(719163 + t // 24) - timedelta(days=0 if ev.get("user") else 1); rows = []
    for k in range(ev.get("days", 6)):
        d = d0 + timedelta(days=k)
        for x in csv_rows(fetch("%s/daily/klines/%s/1m/%s-1m-%s.zip" % (FUT, s, s, d.isoformat()), tries=2)):
            try:
                ts = int(x[0]); ts = ts // 1000 if ts > 10 ** 14 else ts
                rows.append([ts // 60000, float(x[1]), float(x[2]), float(x[3]), float(x[4]), round(float(x[7])), round(float(x[10]))])
            except Exception:  # noqa: BLE001
                pass
    if rows:
        with gzip.open("%s/%s_%d.json.gz" % (OUT, s, t), "wt") as f:
            json.dump({"s": s, "t": t, "k": rows}, f, separators=(",", ":"))
    return s, len(rows)


if __name__ == "__main__":
    evs = json.load(open("research/collapse_events.json")); log = {}
    with ThreadPoolExecutor(12) as ex:
        for (s, n), ev in zip(ex.map(one, evs), evs):
            log["%s_%d" % (s, ev["t"])] = n
    json.dump({"finished": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "events": len(evs), "ok": sum(1 for v in log.values() if v > 1000), "log": log}, open(OUT + "/_log.json", "w"))
