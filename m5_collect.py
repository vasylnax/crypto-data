"""П'ятихвилинні метрики Binance (OI, натовп лонг/шорт, топ-трейдери, тейкери) навколо обвалів парабол. Вихід /tmp/m5/<SYM>_<t>.json.gz (гілка bt-m5)."""
import gzip, json, os, time, calendar
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from bth_collect import fetch, csv_rows, FUT, fl

OUT = "/tmp/m5"; os.makedirs(OUT, exist_ok=True)


def one(ev):
    s, t = ev["s"], ev["t"]; d0 = date.fromordinal(719163 + t // 24) - timedelta(days=0 if ev.get("user") else 1); rows = []
    for k in range(ev.get("days", 6)):
        d = d0 + timedelta(days=k)
        for r in csv_rows(fetch("%s/daily/metrics/%s/%s-metrics-%s.zip" % (FUT, s, s, d.isoformat()), tries=2)):
            if len(r) < 8 or len(r[0]) < 16:
                continue
            try:
                ts = calendar.timegm(time.strptime(r[0][:19], "%Y-%m-%d %H:%M:%S")) // 60
            except ValueError:
                continue
            rows.append([ts, fl(r[2]), fl(r[4]), fl(r[5]), fl(r[6]), fl(r[7])])
    if rows:
        with gzip.open("%s/%s_%d.json.gz" % (OUT, s, t), "wt") as f:
            json.dump({"s": s, "t": t, "cols": ["m", "oi", "topacc", "toppos", "crowd", "taker"], "k": rows}, f, separators=(",", ":"))
    return s, len(rows)


if __name__ == "__main__":
    evs = json.load(open("research/collapse_events.json")); log = {}
    with ThreadPoolExecutor(12) as ex:
        for (s, n), ev in zip(ex.map(one, evs), evs):
            log["%s_%d" % (s, ev["t"])] = n
    json.dump({"finished": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "events": len(evs), "ok": sum(1 for v in log.values() if v > 500), "log": log}, open(OUT + "/_log.json", "w"))
