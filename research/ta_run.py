"""TA2 (HYPOTHESES.md 12.12.2026): правило А (шорт «від мінімуму 90 діб >= +58.1% і лонг/шорт рахунків топів >= 3.171», стоп 50 / тейк 15% / 30 діб) у роботі ROB проти v2 і PS.
ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/ta_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, ws2_search as W, rob_run as RB, dx_run as DX


def ta_cands():
    fn = '/tmp/ws3/ta_c.pkl'
    if os.path.exists(fn):
        return pd.read_pickle(fn)
    X, OL, OS, ci, t = W.load(); full = np.isfinite(OL).all(1) & np.isfinite(OS).all(1); del OL, OS; Z = np.load('/tmp/ws3/nf.npz'); names = np.array(S.all_names())
    m = full & (np.nan_to_num(X['from_lo90'], nan=-np.inf) >= .5812) & (np.nan_to_num(Z['topacc'], nan=-np.inf) >= 3.171); idx = np.flatnonzero(m); tl = X['tail'][idx] > 0; rows = []
    for c_ in np.unique(ci[idx]):
        t0, (h, l, c), P = DX.paths(int(c_))
        for k in np.flatnonzero(ci[idx] == c_):
            r, jx = DX.dyn(h, l, c, P, int(t[idx[k]]) - t0, -1, .5, .15, 720, 0, 0, 0, S.COST, S.SLIP, bool(tl[k]))
            if jx >= 0 and np.isfinite(r):
                rows.append(('TA', names[c_], int(t[idx[k]]), int(jx + t0), r))
    C = pd.DataFrame(rows, columns=['k', 's', 't', 'tx', 'r']); C.to_pickle(fn); return C


def show(lab, C, use, cfg):
    old = {k: dict(RB.CFG[k]) for k in RB.CFG}; RB.CFG.update({k: dict(RB.CFG.get(k, {}), **v) for k, v in cfg.items()}); res = []
    for sd in range(5):
        T, _ = RB.run(C, use, (), sd); u = T.k.map(lambda k: RB.CFG[k]['usd']).values; pnl = T.r.values * u; y = np.where(T.t.values < S.T_Y2, 0, np.where(T.t.values < S.T_L, 1, 2)); o = np.argsort(T.tx.values); eq = np.cumsum(pnl[o])
        mon = pd.Series(pnl[o], index=pd.to_datetime(T.tx.values[o] * 3600, unit='s')).resample('ME').sum()
        res.append([(y == k).sum() for k in range(3)] + [pnl[y == k].sum() for k in range(3)] + [mon.min(), (np.maximum.accumulate(eq) - eq).max(), (mon > 0).mean() * 100, T.r.mean() * 100, ((T.tx - T.t).mean()) / 24])
    m = np.median(np.array(res, float), 0); mar = sum(RB.CFG[k]['usd'] * RB.CFG[k]['slots'] / RB.CFG[k]['lev'] for k in use); stp = sum(RB.CFG[k]['usd'] * RB.CFG[k]['slots'] * {'v2': .083, 'TA': .503, 'PS': .503}[k] for k in use)
    print('%-26s угод %4.0f / %4.0f / %4.0f | $ %+7.0f / %+7.0f / %+7.0f | найгірший місяць %+6.0f | просадка $%5.0f | плюсових місяців %2.0f%% | на угоду %+5.2f%%, тримання %4.1f діб | застава $%5.0f, усі стопи одразу −$%4.0f' % (
        lab, *m[:9], m[9], m[10], mar, stp), flush=True)
    RB.CFG.clear(); RB.CFG.update(old)


if __name__ == '__main__':
    assert S.CG3
    C = pd.concat([RB.cands(), ta_cands()], ignore_index=True); RB.CFG['TA'] = dict(usd=300, slots=6, lev=1, side=-1); RB.PRIO.append('TA') if 'TA' not in RB.PRIO else None
    g = C[C.k == 'TA']; print('кандидатів-рядків А: %d на %d монетах; у середньому %+.2f%%, стопів %.0f%%, тейків %.0f%%' % (len(g), g.s.nunique(), g.r.mean() * 100, (g.r <= -.45).mean() * 100, (g.r >= .12).mean() * 100))
    show('v2: 8 × $1,000', C, ['v2'], {})
    show('А: 6 × $300', C, ['TA'], {'TA': dict(slots=6)})
    show('А: 9 × $300', C, ['TA'], {'TA': dict(slots=9)})
    show('А: 18 × $300', C, ['TA'], {'TA': dict(slots=18)})
    show('PS: 6 × $300', C, ['PS'], {})
    show('v2 + А 9 × $300', C, ['v2', 'TA'], {'TA': dict(slots=9)})
    show('PS 6 × $300 + А 9 × $300', C, ['PS', 'TA'], {'TA': dict(slots=9)})
