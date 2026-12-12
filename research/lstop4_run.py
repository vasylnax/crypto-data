"""LSTOP4 (HYPOTHESES.md 12.12.2026): стоп L1 на 2% нижче ліквідації плеча 2 від вершини пампу. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/lstop4_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np
import st_lib as S, l1a_run as A, lstop_run as L

VAR = [('база 34%', 0, 0, 0), ('В30 × 0.55 − 2%', 720, .55, .15), ('В30 × 0.50 − 2%', 720, .50, .15), ('В7 × 0.55 − 2%', 168, .55, .15), ('В7 × 0.50 − 2%', 168, .50, .15), ('В30 × 0.55 − 2%, не менше 25%', 720, .55, .25), ('В30 × 0.50 − 2%, не менше 25%', 720, .50, .25)]

if __name__ == '__main__':
    assert S.CG3
    H = A.load(); E = A.ev_bot(H, A.mask(H, om=.4)); names = S.all_names(); R = {v[0]: [] for v in VAR}
    for ci, g in E.groupby('ci'):
        df = S.load_st(names[ci]); df = df.loc[:df.c.last_valid_index()]; h, l, c = (df[x].values.astype(float) for x in ('h', 'l', 'c')); P = np.cumsum(np.nan_to_num(df.fr.values)); t0 = int(df.index[0]); n = len(c)
        for t in g.t.values:
            i = int(t) - t0
            if i + 3 >= n or i < 200 or not (c[i] > 0):
                continue
            e = c[i]
            for nm, w, k, lo in VAR:
                s = L.BST if not w else float(np.clip(1 - np.nanmax(h[max(0, i - w + 1):i + 1]) * k * .98 / e, lo, .45)); x = L.sim(h, l, c, P, i, s, 750.0); R[nm].append((int(t), ci, x[0], t0 + x[1], x[2], s))
    split = int(np.median([x[0] for x in R['база 34%']])); ref = None
    for nm, w, k, lo in VAR:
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
        print('%-31s | угод %3d | $ %+6.0f / %+6.0f | просадка $%5.0f | стопів %2.0f%%, тейків %2.0f%% | глибина: медіана %2.0f%%, на нижній межі %2.0f%%, на 45%% — %2.0f%% | найгірша $%+4.0f, усі 8 стопів до −$%4.0f%s' % (
            nm, len(tk), u[0], u[1], dd, np.mean([x[3] == 'стоп' for x in tk]) * 100, np.mean([x[3] == 'тейк' for x in tk]) * 100, np.median(a[:, 3]) * 100, (a[:, 3] <= lo + 1e-4).mean() * 100 if lo else 0, (a[:, 3] >= .4499).mean() * 100, a[:, 1].min(),
            8 * 750 * (np.sort(a[:, 3])[-8:].mean() + .0055), mark))
