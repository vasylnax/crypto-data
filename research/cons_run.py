"""CONS (HYPOTHESES.md 13.12.2026): лімітки по обидва боки довгої консолідації, малий тейк. ST_SUP=cg3 python3 research/cons_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S

VAR = [(L, W, d, T) for L, W in ((72, .06), (168, .10)) for d in (.005, .015) for T in (.01, .02)]

if __name__ == '__main__':
    out = {v: [] for v in VAR}; names = S.all_names()
    for sym in names:
        df = S.load_st(sym); h = df.h.values; l = df.l.values; c = df.c.values; t = df.index.values; n = len(c)
        if n < 400:
            continue
        qv = pd.Series(df.qv.values).rolling(24).sum().values; H = {}; Lo = {}
        for L in (72, 168):
            H[L] = pd.Series(h).rolling(L).max().values; Lo[L] = pd.Series(l).rolling(L).min().values
        for v in VAR:
            L, W, d, T = v; hi, lo = H[L], Lo[L]; cons = (hi / lo - 1 <= W) & (qv >= 3e6); buy = lo * (1 - d); sell = hi * (1 + d)
            hit = np.flatnonzero(cons[:-26] & ((l[1:-25] <= buy[:-26]) | (h[1:-25] >= sell[:-26]))); free = -1
            for i in hit:
                j = i + 1
                if j <= free:
                    continue
                side = 1 if l[j] <= buy[i] else -1
                if l[j] <= buy[i] and h[j] >= sell[i]:
                    continue                                              # обидві лімітки в одну годину — пропуск
                e = buy[i] if side > 0 else sell[i]; sp = e * (1 - side * 2 * T); tp = e * (1 + side * T); r = None
                if (side > 0 and l[j] <= sp) or (side < 0 and h[j] >= sp):
                    r = -2 * T - .003; x = j
                elif (side > 0 and c[j] >= tp) or (side < 0 and c[j] <= tp):
                    r = T; x = j
                else:
                    for x in range(j + 1, j + 25):
                        if (side > 0 and l[x] <= sp) or (side < 0 and h[x] >= sp):
                            r = -2 * T - .003; break
                        if (side > 0 and h[x] >= tp) or (side < 0 and l[x] <= tp):
                            r = T; break
                    if r is None:
                        r = side * (c[x] / e - 1)
                out[v].append((t[j], side, r - .001)); free = x
    for v in VAR:
        a = np.array(out[v]); tt = a[:, 0]; sd = a[:, 1]; r = a[:, 2]; tr = tt < S.T_L; y1 = tt < S.T_Y2; f = lambda m: (r[m].mean() * 100 if m.any() else 0)
        print('L %3d год, діапазон <= %2.0f%%, лімітка %.1f%%, тейк %d%%: угод %6d | навчання %+.2f%% (t %+.1f; роки %+.2f / %+.2f) | останній рік %+.2f%% (t %+.1f, угод %d) | лонг %+.2f%%, шорт %+.2f%% | тейків %.0f%%, стопів %.0f%%' % (
            v[0], v[1] * 100, v[2] * 100, v[3] * 100, len(r), f(tr), S.tweek(r[tr], tt[tr]), f(y1), f(tr & ~y1), f(~tr), S.tweek(r[~tr], tt[~tr]), (~tr).sum(), f(sd > 0), f(sd < 0), (np.abs(r + .001 - v[3]) < 1e-9).mean() * 100, (r < -2 * v[3]).mean() * 100))
