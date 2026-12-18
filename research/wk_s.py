"""WK-S (HYPOTHESES.md 18.12.2026, WK): єдине правило пошуку WK, що пережило контроль усередині мережі, — K40 (шорт «спот-обсяг / обсяг ф'ючерсу >= 0.3128» і
«частка бірж за 4 тижні >= +1.983 пп», стоп 50 / без тейка / 14 діб) — з місцями 6 × $300, окремо й разом із PS + CR. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/wk_s.py"""
import os, sys, pickle, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, ws2_search as W, rob_run as RB, dx_run as DX

if __name__ == '__main__':
    assert S.CG3
    P = pickle.load(open('/tmp/ws3/wk.pkl', 'rb')); T = pickle.load(open('/tmp/ws3/wk_test.pkl', 'rb')); o = [x for x in T if x['ok'] and [P['C'][a][0] for a in x['rule']] == ['spot_share', 'd_cex28']][0]
    rule = [P['C'][a] for a in o['rule']]; print('правило:', rule, S.exit_names(-1)[o['e']]); assert o['side'] == -1 and S.exit_names(-1)[o['e']] == 'стоп 50 / без тейка / 14 діб'
    X, OL, OS, ci, t = W.load(); full = np.isfinite(OL).all(1) & np.isfinite(OS).all(1); del OL, OS; Z = np.load('/tmp/ws3/wk.npz'); src = [np.load('/tmp/ws3/%s.npz' % k) for k in ('nf', 'nf2')]; names = np.array(S.all_names())
    def col(f):
        if f in X:
            return X[f]
        if f in Z.files:
            return Z[f]
        for z in src:
            if f in z.files:
                return z[f]
        raise KeyError(f)
    m = full.copy()
    for f, op, th in rule:
        x = col(f); m &= (np.nan_to_num(x, nan=np.inf) <= th) if op == '<=' else (np.nan_to_num(x, nan=-np.inf) >= th)
    idx = np.flatnonzero(m); tl = X['tail'][idx] > 0; rows = []
    for c_ in np.unique(ci[idx]):
        t0, (h, l, c), Pp = DX.paths(int(c_))
        for k in np.flatnonzero(ci[idx] == c_):
            r, jx = DX.dyn(h, l, c, Pp, int(t[idx[k]]) - t0, -1, .5, 1e9, 336, 0, 0, 0, S.COST, S.SLIP, bool(tl[k]))
            if jx >= 0 and np.isfinite(r):
                rows.append(('K40', names[c_], int(t[idx[k]]), int(jx + t0), r))
    CH = pd.DataFrame(rows, columns=['k', 's', 't', 'tx', 'r']); print('рядків-кандидатів %d, монет %d' % (len(CH), CH.s.nunique())); C = pd.concat([RB.cands(), CH], ignore_index=True)
    RB.CFG['K40'] = dict(usd=300, slots=6, lev=1, side=-1); RB.PRIO.append('K40'); RB.CFG['PS'] = dict(RB.CFG['PS'], usd=300, slots=6); RB.CFG['CR'] = dict(RB.CFG['CR'], usd=300, slots=4)
    def show(lab, use):
        res = []
        for sd in range(5):
            Tr, _ = RB.run(C, use, (), sd); u = Tr.k.map(lambda k: RB.CFG[k]['usd']).values; pnl = Tr.r.values * u; y = np.where(Tr.t.values < S.T_Y2, 0, np.where(Tr.t.values < S.T_L, 1, 2)); od = np.argsort(Tr.tx.values); eq = np.cumsum(pnl[od])
            res.append([(y == k).sum() for k in range(3)] + [pnl[y == k].sum() for k in range(3)] + [(np.maximum.accumulate(eq) - eq).max(), Tr.r.mean() * 100, (Tr.r <= -.45).mean() * 100, Tr.s.nunique()])
        mm = np.median(np.array(res, float), 0); print('%-16s угод %3.0f / %3.0f / %3.0f | $ %+6.0f / %+6.0f / %+6.0f | просадка $%4.0f | на угоду %+5.1f%%, стопів %2.0f%% | монет %3.0f' % (lab, *mm)); return mm
    show('K40 окремо', ['K40']); b = show('PS + CR', ['PS', 'CR']); mm = show('PS + CR + K40', ['PS', 'CR', 'K40']); print('     додає: $ %+5.0f / %+5.0f / %+5.0f' % tuple(mm[3:6] - b[3:6]))
