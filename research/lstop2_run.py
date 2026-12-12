"""LSTOP2 (HYPOTHESES.md 12.12.2026): стоп L1 під ліквідацією плеча 4 / 5 від головного рівня набору лонгів (найбільший приріст OI за ціною). ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/lstop2_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np
import st_lib as S, l1a_run as A, lstop_run as L


def main_level(c, oi, i, win):
    a = max(1, i - win); d = oi[a:i] - oi[a - 1:i - 1]; px = c[a:i]; ok = np.isfinite(d) & (d > 0) & np.isfinite(px) & (px > 0)
    if not ok.any():
        return np.nan
    b = np.floor(np.log(px[ok]) / np.log(1.02)).astype(int); w = d[ok] * px[ok]; u, inv = np.unique(b, return_inverse=True); m = np.bincount(inv, weights=w); return float(1.02 ** (u[m.argmax()] + .5))


if __name__ == '__main__':
    assert S.CG3
    H = A.load(); E = A.ev_bot(H, A.mask(H, om=.4)); names = S.all_names(); VAR = [('база 34%', 0, 0), ('30 діб, плече 5', 720, 5), ('30 діб, плече 4', 720, 4), ('7 діб, плече 5', 168, 5), ('7 діб, плече 4', 168, 4)]; R = {v[0]: [] for v in VAR}; REL = []
    for ci, g in E.groupby('ci'):
        df = S.load_st(names[ci]); df = df.loc[:df.c.last_valid_index()]; h, l, c, oi = (df[x].values.astype(float) for x in ('h', 'l', 'c', 'oi')); P = np.cumsum(np.nan_to_num(df.fr.values)); t0 = int(df.index[0]); n = len(c)
        for t in g.t.values:
            i = int(t) - t0
            if i + 3 >= n or i < 200 or not (c[i] > 0):
                continue
            e = c[i]; lv = {w: main_level(c, oi, i, w) for w in (720, 168)}; REL.append(lv[720] / e - 1)
            for nm, w, k in VAR:
                s = L.BST if not w or not np.isfinite(lv[w]) else float(np.clip(1 - lv[w] * (1 - .9 / k) / e + L.BUF, .20, .50)); x = L.sim(h, l, c, P, i, s, 750.0); R[nm].append((int(t), ci, x[0], t0 + x[1], x[2], s))
    REL = np.array(REL); print('головний рівень набору (30 діб) відносно ціни входу: медіана %+.0f%%; вище входу в %.0f%% сигналів; у межах ±10%% від входу — %.0f%%' % (np.nanmedian(REL) * 100, (REL > 0).mean() * 100, (np.abs(REL) <= .1).mean() * 100))
    split = int(np.median([x[0] for x in R['база 34%']])); ref = None
    for nm, w, k in VAR:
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
        print('%-16s | угод %3d | $ %+6.0f / %+6.0f | просадка $%5.0f | стопів %2.0f%%, тейків %2.0f%% | глибина стопа: медіана %2.0f%%, на межі 20%% — %2.0f%%, на межі 50%% — %2.0f%% | найгірша $%+4.0f%s' % (
            nm, len(tk), u[0], u[1], dd, np.mean([x[3] == 'стоп' for x in tk]) * 100, np.mean([x[3] == 'тейк' for x in tk]) * 100, np.median(a[:, 3]) * 100, (a[:, 3] <= .2001).mean() * 100, (a[:, 3] >= .4999).mean() * 100, a[:, 1].min(), mark))
