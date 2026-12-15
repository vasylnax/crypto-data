"""MAG-1 (HYPOTHESES.md 15.12.2026): чи тягне ціну скупчення ліквідацій шортів на +10…20%. ST_SUP=cg3 python3 research/mag_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
from numpy.lib.stride_tricks import sliding_window_view as SW
import st_lib as S

if __name__ == '__main__':
    R = []
    for sym in S.all_names():
        df = S.load_st(sym); c = df.c.values; h = df.h.values; l = df.l.values; oi = df.oi.values; t = df.index.values; n = len(c)
        if n < 600:
            continue
        qv = pd.Series(df.qv.values).rolling(24).sum().values; d = np.r_[0, np.maximum(np.diff(oi), 0)] * c / 3; d = np.nan_to_num(d)
        I = np.arange(170, n - 169, 24); I = I[(qv[I] >= 2e6) & np.isfinite(oi[I]) & (oi[I] > 0)]
        if not len(I):
            continue
        J = I[:, None] - np.arange(1, 169)[None, :]                                  # лаги 1..168
        # найвища/найнижча ціна на відрізку (j, i]
        mh = np.maximum.accumulate(h[J + 1], axis=1); ml = np.minimum.accumulate(l[J + 1], axis=1); cj = c[J]; dj = d[J]; ci = c[I][:, None]; up = np.zeros(len(I)); dn = np.zeros(len(I))
        for lv in (10, 25, 50):
            sl = cj * (1 + .9 / lv); gl = cj * (1 - .9 / lv)
            up += (dj * ((mh < sl) & (sl > ci * 1.10) & (sl <= ci * 1.20))).sum(1); dn += (dj * ((ml > gl) & (gl < ci * .90) & (gl >= ci * .80))).sum(1)
        oid = oi[I] * c[I]; fh = SW(h, 168)[I + 1].max(1) / c[I] - 1; fl = SW(l, 168)[I + 1].min(1) / c[I] - 1
        hu = SW(h, 168)[I + 1] >= (c[I] * 1.15)[:, None]; hd = SW(l, 168)[I + 1] <= (c[I] * .85)[:, None]
        tu = np.where(hu.any(1), hu.argmax(1), 10**6); td = np.where(hd.any(1), hd.argmax(1), 10**6); first = np.where((tu == 10**6) & (td == 10**6), 0, np.where(tu < td, 1, -1))
        R.append(np.c_[t[I], up / oid, dn / oid, fh >= .15, fl <= -.15, first, c[I] / c[I - 24] - 1])
    A = pd.DataFrame(np.vstack(R), columns=['t', 'up', 'dn', 'tu', 'td', 'f', 'r24']); A['x2'] = np.log((A.up + 1e-4) / (A.dn + 1e-4)); mid = A.t.median()
    print('монето-днів', len(A), '| база: торкнулась +15%% за 7 діб %.0f%%, −15%% %.0f%%, спершу +15%% %.0f%%, спершу −15%% %.0f%%' % (A.tu.mean() * 100, A.td.mean() * 100, (A.f > 0).mean() * 100, (A.f < 0).mean() * 100))
    def show(B, col, lab):
        q = B[col].quantile([1 / 3, 2 / 3, .9]).values
        for name, m in (('нижня третина', B[col] <= q[0]), ('середня', (B[col] > q[0]) & (B[col] < q[1])), ('верхня третина', B[col] >= q[1]), ('верхні 10%', B[col] >= q[2])):
            g = B[m]; print('  %s, %-14s (%6d): +15%% торкнулась %.0f%% | −15%% %.0f%% | спершу +15%%: %.0f%% (половини %.0f / %.0f) | спершу −15%%: %.0f%% | медіана значення %.3f' % (
                lab, name, len(g), g.tu.mean() * 100, g.td.mean() * 100, (g.f > 0).mean() * 100, (g[g.t < mid].f > 0).mean() * 100, (g[g.t >= mid].f > 0).mean() * 100, (g.f < 0).mean() * 100, g[col].median()))
    show(A, 'up', 'X1 шорти +10…20% / OI'); show(A, 'x2', 'X2 шорти до лонгів')
    P = A[A.r24 >= .15]; print('після росту на 15%+ за добу:', len(P), '| база: +15%% %.0f%%, −15%% %.0f%%, спершу +15%% %.0f%%, спершу −15%% %.0f%%' % (P.tu.mean() * 100, P.td.mean() * 100, (P.f > 0).mean() * 100, (P.f < 0).mean() * 100))
    show(P, 'up', 'X1'); show(P, 'x2', 'X2')
    g = P[(P.up >= .09) & (P.up <= .17) & (P.x2.between(-.2, .6))]; print('як SYN зараз (після +15%% за добу, шорти 9–17%% OI, відношення близько 1.2): %d випадків | +15%% %.0f%% | −15%% %.0f%% | спершу +15%% %.0f%% | спершу −15%% %.0f%%' % (len(g), g.tu.mean() * 100, g.td.mean() * 100, (g.f > 0).mean() * 100, (g.f < 0).mean() * 100))
