"""LSTOP3 (HYPOTHESES.md 12.12.2026): стоп L1 від вершини пампу — ліквідація плеча 2 / 3 від точки, де ціна зупинилась угорі. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/lstop3_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np
import st_lib as S, l1a_run as A, lstop_run as L


def shelf(c, i, win=720, need=6):
    x = c[max(0, i - win + 1):i + 1]; x = x[np.isfinite(x) & (x > 0)]
    if not len(x):
        return np.nan
    b = np.floor(np.log(x) / np.log(1.02)).astype(int); u, n = np.unique(b, return_counts=True); ok = u[n >= need]; return float(1.02 ** (ok.max() + .5)) if len(ok) else float(x.max())


if __name__ == '__main__':
    assert S.CG3
    H = A.load(); E = A.ev_bot(H, A.mask(H, om=.4)); names = S.all_names(); VAR = [('база 34%', '', 0)] + [('%s, плече %d' % (nm, k), nm, k) for nm in ('В30', 'В7', 'П30') for k in (2, 3)]; R = {v[0]: [] for v in VAR}; REL = []
    for ci, g in E.groupby('ci'):
        df = S.load_st(names[ci]); df = df.loc[:df.c.last_valid_index()]; h, l, c = (df[x].values.astype(float) for x in ('h', 'l', 'c')); P = np.cumsum(np.nan_to_num(df.fr.values)); t0 = int(df.index[0]); n = len(c)
        for t in g.t.values:
            i = int(t) - t0
            if i + 3 >= n or i < 200 or not (c[i] > 0):
                continue
            e = c[i]; top = {'В30': np.nanmax(h[max(0, i - 719):i + 1]), 'В7': np.nanmax(h[max(0, i - 167):i + 1]), 'П30': shelf(c, i)}; REL.append((e / top['В30'] - 1, e / top['П30'] - 1))
            for nm, tp, k in VAR:
                s = L.BST if not k else float(np.clip(1 - top[tp] * (1 - .9 / k) / e, .15, .50)); x = L.sim(h, l, c, P, i, s, 750.0); R[nm].append((int(t), ci, x[0], t0 + x[1], x[2], s))
    REL = np.array(REL); print('вхід відносно вершини 30 діб: медіана %+.0f%% (чверті %+.0f%% … %+.0f%%); відносно «полиці»: медіана %+.0f%%' % (np.median(REL[:, 0]) * 100, np.quantile(REL[:, 0], .25) * 100, np.quantile(REL[:, 0], .75) * 100, np.median(REL[:, 1]) * 100))
    split = int(np.median([x[0] for x in R['база 34%']])); ref = None
    for nm, tp, k in VAR:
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
        print('%-14s | угод %3d | $ %+6.0f / %+6.0f | просадка $%5.0f | стопів %2.0f%%, тейків %2.0f%% | глибина стопа: медіана %2.0f%%, на межі 15%% — %2.0f%%, на межі 50%% — %2.0f%% | найгірша $%+4.0f%s' % (
            nm, len(tk), u[0], u[1], dd, np.mean([x[3] == 'стоп' for x in tk]) * 100, np.mean([x[3] == 'тейк' for x in tk]) * 100, np.median(a[:, 3]) * 100, (a[:, 3] <= .1501).mean() * 100, (a[:, 3] >= .4999).mean() * 100, a[:, 1].min(), mark))
