"""FC2, хвилинна частина (research/HYPOTHESES.md, 11.12.2026): ціна навколо великих виплат фандингу. Події — research/replay/fc_events.json.gz [монета, година виплати, попередня ставка, ставка].
Для кожної події з місячного архіву хвилинних свічок Binance: ціна відносно закриття останньої хвилини перед виплатою. FCM_SHARD=k/n → /tmp/fcm/fcm_k.csv"""
import csv, gzip, json, os, time
from collections import defaultdict
import numpy as np
import pi_collect as P

OUT = "/tmp/fcm"; os.makedirs(OUT, exist_ok=True); AT = (-60, -15, -5, 1, 2, 5, 15, 60)


def main():
    ev = json.load(gzip.open("research/replay/fc_events.json.gz", "rt")); k, nsh = (int(x) for x in os.environ.get("FCM_SHARD", "0/1").split("/")); by = defaultdict(list)
    for s, t, pf, f in ev:
        by[s].append((t, pf, f))
    syms = [s for i, s in enumerate(sorted(by)) if i % nsh == k]; t0 = time.time(); n = 0
    with open("%s/fcm_%d.csv" % (OUT, k), "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["s", "t", "prev", "rate", "open0"] + ["c%+d" % a for a in AT] + ["lo5", "hi5"])
        for i, s in enumerate(syms):
            mons = defaultdict(list)
            for t, pf, f in by[s]:
                mons[time.strftime("%Y-%m", time.gmtime(t * 3600))].append((t, pf, f))
            for ym, L in sorted(mons.items()):
                try:
                    d = P.kl("klines", s, ym)
                except Exception as e:  # noqa: BLE001
                    print(s, ym, "ERR", type(e).__name__, flush=True); d = None
                if d is None:
                    continue
                d = d[~d.index.duplicated()]; ix = d.index.values; o = d.o.values; c = d.c.values; lo = d.l.values; hi = d.h.values; pos = {int(m): j for j, m in enumerate(ix)}
                for t, pf, f in L:
                    mT = t * 60; j = pos.get(mT - 1)                       # остання хвилина перед виплатою
                    if j is None or j + 61 >= len(c) or j - 60 < 0 or not c[j] > 0 or ix[j + 60] != mT + 59:
                        continue
                    e = c[j]; g = lambda a: round(c[j + a] / e - 1, 6) if a > 0 else round(c[j + a] / e - 1, 6)
                    w.writerow([s, t, pf, f, round(o[j + 1] / e - 1, 6)] + [g(a) for a in AT] + [round(np.min(lo[j + 1:j + 6]) / e - 1, 6), round(np.max(hi[j + 1:j + 6]) / e - 1, 6)]); n += 1
            if i % 10 == 9 or i == len(syms) - 1:
                fh.flush(); print(i + 1, "із", len(syms), s, "подій записано", n, round(time.time() - t0), "с", flush=True)


if __name__ == "__main__":
    main()
