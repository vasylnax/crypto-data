"""LSTOP5 (HYPOTHESES.md 12.12.2026): стоп L1 від «полиці після вершини пампу». ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/lstop5_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np
import st_lib as S, l1a_run as A, lstop_run as L

VAR = [('база 34%', '', 0), ('найдовша полиця, плече 2', 'D', .55), ('найдовша полиця, плече 3', 'D', .70), ('перша зупинка, плече 2', 'P', .55), ('перша зупинка, плече 3', 'P', .70)]


def shelves(h, l, c, i):
    a = max(0, i - 719); it = a + int(np.nanargmax(h[a:i + 1])); top = h[it]; D = P = np.nan
    x = c[it + 1:i + 1]; x = x[np.isfinite(x) & (x > 0)]
    if len(x) >= 6:
        b = np.floor(np.log(x) / np.log(1.02)).astype(int); u, n = np.unique(b, return_counts=True)
        if n.max() >= 6:
            D = float(1.02 ** (u[n.argmax()] + .5))
    for j in range(it + 1, i - 10):
        hh = np.nanmax(h[j:j + 12]); ll = np.nanmin(l[j:j + 12]); m = np.nanmean(c[j:j + 12])
        if m > 0 and (hh - ll) / m <= .08:
            P = float(m); break
    return top, D, P


if __name__ == '__main__':
    assert S.CG3
    H = A.load(); E = A.ev_bot(H, A.mask(H, om=.4)); names = S.all_names(); R = {v[0]: [] for v in VAR}; Q = []
    for ci, g in E.groupby('ci'):
        df = S.load_st(names[ci]); df = df.loc[:df.c.last_valid_index()]; h, l, c = (df[x].values.astype(float) for x in ('h', 'l', 'c')); P = np.cumsum(np.nan_to_num(df.fr.values)); t0 = int(df.index[0]); n = len(c)
        for t in g.t.values:
            i = int(t) - t0
            if i + 3 >= n or i < 200 or not (c[i] > 0):
                continue
            e = c[i]; top, D, Pp = shelves(h, l, c, i); lv = {'D': D, 'P': Pp}; Q.append((D / top - 1, D / e - 1, Pp / top - 1, Pp / e - 1))
            for nm, kind, k in VAR:
                s = L.BST if not kind or not np.isfinite(lv[kind]) else float(np.clip(1 - lv[kind] * k * .98 / e, .15, .45)); x = L.sim(h, l, c, P, i, s, 750.0); R[nm].append((int(t), ci, x[0], t0 + x[1], x[2], s))
    Q = np.array(Q); print('сигналів %d | найдовша полиця: є в %.0f%%, від вершини %+.0f%%, від входу %+.0f%% (медіани) | перша зупинка: є в %.0f%%, від вершини %+.0f%%, від входу %+.0f%%' % (
        len(Q), np.isfinite(Q[:, 0]).mean() * 100, np.nanmedian(Q[:, 0]) * 100, np.nanmedian(Q[:, 1]) * 100, np.isfinite(Q[:, 2]).mean() * 100, np.nanmedian(Q[:, 2]) * 100, np.nanmedian(Q[:, 3]) * 100))
    split = int(np.median([x[0] for x in R['база 34%']])); ref = None
    for nm, kind, k in VAR:
        op = []; tk = []
        for t, ci, pnl, e, why, s in sorted(R[nm]):
            op = [(ee, cc) for ee, cc in op if ee > t]
            if len(op) >= 8 or any(cc == ci for ee, cc in op):
                continue
            op.append((e, ci)); tk.append((t, pnl, e, why, s))
        a = np.array([(x[0], x[1], x[2], x[4]) for x in tk], float); h2 = a[:, 0] >= split; o = np.argsort(a[:, 2]); eq = np.cumsum(a[o, 1]); dd = (np.maximum.accumulate(np.r_[0, eq]) - np.r_[0, eq]).max(); u = (a[~h2, 1].sum(), a[h2, 1].sum())
        if ref is None:
            ref = (u, dd); mark = '  (база)'
        else:
            mark = '  ← КРАЩЕ' if u[0] > ref[0][0] and u[1] > ref[0][1] and dd <= 1.25 * ref[1] else ''
        print('%-25s | угод %3d | $ %+6.0f / %+6.0f | просадка $%5.0f | стопів %2.0f%%, тейків %2.0f%% | глибина: медіана %2.0f%%, на межі 15%% — %2.0f%%, на 45%% — %2.0f%% | найгірша $%+4.0f%s' % (
            nm, len(tk), u[0], u[1], dd, np.mean([x[3] == 'стоп' for x in tk]) * 100, np.mean([x[3] == 'тейк' for x in tk]) * 100, np.median(a[:, 3]) * 100, (a[:, 3] <= .1501).mean() * 100, (a[:, 3] >= .4499).mean() * 100, a[:, 1].min(), mark))
