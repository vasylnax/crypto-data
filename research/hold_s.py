"""HOLD-S (HYPOTHESES.md 17.12.2026): чотири зараховані шорти HOLD з місцями і разом із PS + CR. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/hold_s.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, ws2_search as W, rob_run as RB, dx_run as DX

INF = np.inf

if __name__ == '__main__':
    assert S.CG3
    fn = '/tmp/ws3/hold_s.pkl'
    if os.path.exists(fn):
        CH = pd.read_pickle(fn)
    else:
        X, OL, OS, ci, t = W.load(); full = np.isfinite(OL).all(1) & np.isfinite(OS).all(1); del OL, OS; Z = np.load('/tmp/ws3/hold.npz'); NF = np.load('/tmp/ws3/nf.npz'); names = np.array(S.all_names())
        ge = lambda v, th: np.nan_to_num(v, nan=-INF) >= th; le = lambda v, th: np.nan_to_num(v, nan=INF) <= th
        R = (('H8', ge(Z['d_whale'], .003375) & ge(Z['newbig'], 3), (.5, .5, 720)), ('H9', le(NF['crowd_top'], -.3691) & ge(Z['cex'], .3141), (.3, .5, 720)),
             ('H21', ge(X['crowd'], 3.399) & le(Z['d_whale'], -.006054), (.5, .5, 720)), ('H25', ge(X['toppos'], 1.899) & ge(Z['d_whale'], .01058), (.3, .3, 720)))
        rows = []
        for lab, m, (st, tp, hd) in R:
            idx = np.flatnonzero(full & m); tl = X['tail'][idx] > 0
            for c_ in np.unique(ci[idx]):
                t0, (h, l, c), P = DX.paths(int(c_))
                for k in np.flatnonzero(ci[idx] == c_):
                    r, jx = DX.dyn(h, l, c, P, int(t[idx[k]]) - t0, -1, st, tp, hd, 0, 0, 0, S.COST, S.SLIP, bool(tl[k]))
                    if jx >= 0 and np.isfinite(r):
                        rows.append((lab, names[c_], int(t[idx[k]]), int(jx + t0), r))
        CH = pd.DataFrame(rows, columns=['k', 's', 't', 'tx', 'r']); CH.to_pickle(fn)
    print('рядків-кандидатів:', CH.k.value_counts().to_dict()); C = pd.concat([RB.cands(), CH], ignore_index=True)
    for k in ('H8', 'H9', 'H21', 'H25'):
        RB.CFG[k] = dict(usd=300, slots=6, lev=1, side=-1)
        if k not in RB.PRIO:
            RB.PRIO.append(k)
    RB.CFG['PS'] = dict(RB.CFG['PS'], usd=300, slots=6); RB.CFG['CR'] = dict(RB.CFG['CR'], usd=300, slots=4)
    def show(lab, use):
        res = []
        for sd in range(5):
            T, _ = RB.run(C, use, (), sd); u = T.k.map(lambda k: RB.CFG[k]['usd']).values; pnl = T.r.values * u; y = np.where(T.t.values < S.T_Y2, 0, np.where(T.t.values < S.T_L, 1, 2)); o = np.argsort(T.tx.values); eq = np.cumsum(pnl[o])
            res.append([(y == k).sum() for k in range(3)] + [pnl[y == k].sum() for k in range(3)] + [(np.maximum.accumulate(eq) - eq).max(), T.r.mean() * 100, (T.r <= -.28).mean() * 100, T.s.nunique()])
        m = np.median(np.array(res, float), 0); print('%-22s угод %3.0f / %3.0f / %3.0f | $ %+6.0f / %+6.0f / %+6.0f | просадка $%4.0f | на угоду %+5.1f%%, стопів %2.0f%% | монет %3.0f' % (lab, *m)); return m
    for k in ('H8', 'H9', 'H21', 'H25'):
        show(k + ' окремо', [k])
    b = show('PS + CR', ['PS', 'CR'])
    for k in ('H8', 'H9', 'H21', 'H25'):
        m = show('PS + CR + ' + k, ['PS', 'CR', k]); print('     додає: $ %+5.0f / %+5.0f / %+5.0f' % tuple(m[3:6] - b[3:6]))
    m = show('PS + CR + H8 + H25', ['PS', 'CR', 'H8', 'H25']); print('     додає: $ %+5.0f / %+5.0f / %+5.0f' % tuple(m[3:6] - b[3:6]))
