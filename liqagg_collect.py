"""LQA (HYPOTHESES.md 11.12.2026): суми ліквідацій лонгів і шортів по монеті за кожну годину безкоштовних днів Tardis (1-ше число місяця, з 11.2023). → /tmp/liqagg/agg.csv.gz"""
import csv, gzip, json, os
from datetime import date
import numpy as np
import liq_collect as L

OUT = "/tmp/liqagg"; os.makedirs(OUT, exist_ok=True)


def main():
    log = []
    with gzip.open(OUT + "/agg.csv.gz", "wt", newline="") as f:
        w = csv.writer(f); w.writerow(["day", "s", "hour", "long_usd", "short_usd"])
        for d in L.days():
            if d < date(2023, 11, 1):
                continue
            r = L.liq_day(d)
            if not r:
                log.append({"day": d.isoformat(), "err": "немає файла"}); print(d, "немає файла", flush=True); continue
            out, n = r
            for s, (lg, sh) in sorted(out.items()):
                a = lg.reshape(24, 60).sum(1); b = sh.reshape(24, 60).sum(1)
                for h in np.flatnonzero((a > 0) | (b > 0)):
                    w.writerow([d.isoformat(), s, int(h), round(float(a[h]), 1), round(float(b[h]), 1)])
            log.append({"day": d.isoformat(), "rows": n, "coins": len(out)}); print(d, n, len(out), flush=True)
    json.dump(log, open(OUT + "/_log.json", "w"))


if __name__ == "__main__":
    main()
