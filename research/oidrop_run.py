"""OIDROP (HYPOTHESES.md 14.12.2026): OI упав на 20%+ за 48 год, а відношення лонг/шорт за рахунками виросло. Опис. ST_SUP=cg3 python3 research/oidrop_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np
import st_lib as S

def first(c, h, l, i, H=720):
    e = c[i]; up = np.flatnonzero(h[i + 1:i + 1 + H] >= e * 1.2); dn = np.flatnonzero(l[i + 1:i + 1 + H] <= e * .8)
    u = up[0] if len(up) else 10**9; d = dn[0] if len(dn) else 10**9
    return 0 if u == d == 10**9 else (1 if u < d else -1)

if __name__ == '__main__':
    # oi у даних — у монетах (виправлено 15.12: раніше ділив на ціну)
    R = {'подія': [], 'OI впав, відношення ні': [], 'база': []}
    for sym in S.all_names():
        df = S.load_st(sym); c = df.c.values; h = df.h.values; l = df.l.values; n = len(c)
        if n < 1000 or 'crowd' not in df:
            continue
        q = df.oi.values; cr = df.crowd.values; last = {k: -10**9 for k in R}
        for i in range(72, n - 721, 6):
            if not (np.isfinite(q[i]) and np.isfinite(q[i - 48]) and q[i - 48] > 0 and np.isfinite(cr[i]) and np.isfinite(cr[i - 48]) and cr[i - 48] > 0):
                continue
            dq = q[i] / q[i - 48] - 1; dc = cr[i] / cr[i - 48] - 1; dp = c[i] / c[i - 48] - 1; calm = -.15 <= dp <= .05
            k = 'подія' if (dq <= -.2 and dc >= .3 and calm) else ('OI впав, відношення ні' if (dq <= -.2 and abs(dc) < .1 and calm) else None)
            for kk in ([k] if k else []) + (['база'] if i % 24 == 0 else []):
                if kk != 'база' and i - last[kk] < 168:
                    continue
                last[kk] = i; R[kk].append((c[i + 168] / c[i] - 1, c[i + 720] / c[i] - 1, first(c, h, l, i)))
    for k, v in R.items():
        a = np.array(v); f = a[:, 2]
        print('%-24s подій %6d | 7 діб: середня %+.1f%%, медіана %+.1f%%, плюсових %.0f%% | 30 діб: середня %+.1f%%, медіана %+.1f%%, плюсових %.0f%% | спершу +20%%: %.0f%%, спершу −20%%: %.0f%%, ні те ні те: %.0f%%' % (
            k, len(a), a[:, 0].mean() * 100, np.median(a[:, 0]) * 100, (a[:, 0] > 0).mean() * 100, a[:, 1].mean() * 100, np.median(a[:, 1]) * 100, (a[:, 1] > 0).mean() * 100, (f > 0).mean() * 100, (f < 0).mean() * 100, (f == 0).mean() * 100))
