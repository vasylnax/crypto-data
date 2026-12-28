"""PSX (HYPOTHESES.md 29.12.2026): тейк PS більший за 15% і набір «лише PS + HS».
Спершу hold_prep.py і hold2_build.py. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/psx_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, ws2_search as W, rob_run as RB, dx_run as DX, ent_run as E, exc_run as X

INF = np.inf
PSV = [('тейк 20%, 14 діб', .20, 336), ('тейк 30%, 14 діб', .30, 336), ('тейк 45%, 14 діб', .45, 336), ('тейк 30%, 30 діб', .30, 720)]


def ps_alt(C, tp, hd):
    names = {s: i for i, s in enumerate(S.all_names())}; m = (C.k == 'PS').values; r2 = C.r.values.copy(); tx2 = C.tx.values.copy()
    for s, g in C[m].groupby('s'):
        t0, (h, l, c), P = DX.paths(names[s])
        for i_row, t in zip(g.index, g.t.values):
            r, jx = DX.dyn(h, l, c, P, int(t) - t0, -1, .5, tp, hd, 0, 0., 0., S.COST, S.SLIP, True)
            if jx >= 0 and np.isfinite(r):
                r2[i_row] = r; tx2[i_row] = jx + t0
            else:
                r2[i_row] = np.nan
    C2 = C.copy(); C2['r'] = r2; C2['tx'] = tx2
    return C2[np.isfinite(C2.r.values)].reset_index(drop=True)


def hs_cands():
    Xp, OL, OS, ci, t = W.load(); full = np.isfinite(OL).all(1) & np.isfinite(OS).all(1); del OL, OS; Z = np.load('/tmp/ws3/hold2.npz'); names = np.array(S.all_names())
    ge = lambda v, th: np.nan_to_num(v, nan=-INF) >= th
    idx = np.flatnonzero(full & ge(Xp['toppos'], 2.2633979320526123) & ge(Z['d_whale'], 0.011685599572956562)); tl = Xp['tail'][idx] > 0; rows = []
    for c_ in np.unique(ci[idx]):
        t0, (h, l, c), P = DX.paths(int(c_))
        for k in np.flatnonzero(ci[idx] == c_):
            r, jx = DX.dyn(h, l, c, P, int(t[idx[k]]) - t0, -1, .5, .30, 720, 0, 0, 0, S.COST, S.SLIP, bool(tl[k]))
            if jx >= 0 and np.isfinite(r):
                rows.append(('S2', names[c_], int(t[idx[k]]), int(jx + t0), r, 1.0))
    return pd.DataFrame(rows, columns=['k', 's', 't', 'tx', 'r', 'm'])


def main():
    assert S.CG3
    C = E.prep(); C['m'] = 1.0; C = C[['k', 's', 't', 'tx', 'r', 'm']].copy()
    chk = ps_alt(C, .15, 336); a = C[C.k == 'PS'].set_index(['s', 't']).r; b = chk[chk.k == 'PS'].set_index(['s', 't']).r.reindex(a.index)
    print('звірка: PS із тейком 15%% / 14 діб — рядків %d, найбільша розбіжність результату %.5f' % (len(a), float(np.nanmax(np.abs(a.values - b.values)))))
    base = E.ev(C, E.MIX)
    old = RB.CFG['PS']['slots']
    def solo(Cv):
        RB.CFG['PS']['slots'] = 10 ** 6; T, _ = RB.run(Cv, ['PS'], (), 0); RB.CFG['PS']['slots'] = old; trn = T.t.values < S.T_L
        return 'угод без місць %d, на угоду %+.2f%% (навчання %+.2f%%, останній рік %+.2f%%), плюсових %.0f%%, тримали %.1f діб' % (len(T), 100 * T.r.mean(), 100 * T.r[trn].mean(), 100 * T.r[~trn].mean(), 100 * (T.r > 0).mean(), ((T.tx - T.t) / 24).mean())
    print('PS тейк 15%, 14 діб (чинний):', solo(C)); X.line('P0 чинний набір', base)
    ALT = {}
    for lab, tp, hd in PSV:
        C2 = ps_alt(C, tp, hd); ALT[lab] = C2; print('PS ' + lab + ':', solo(C2)); X.line('P0, але PS: ' + lab, E.ev(C2, E.MIX), base)
    H = hs_cands(); RB.CFG['S2'] = dict(usd=300, slots=6, lev=1, side=-1)
    if 'S2' not in RB.PRIO:
        RB.PRIO.append('S2')
    print('\nнабори з HS (тейк 30%); кандидатів HS', len(H))
    CH = pd.concat([C, H], ignore_index=True)
    X.line('лише PS 10 × $550 + HS 6 × $300', E.ev(CH[CH.k.isin(['PS', 'S2'])].reset_index(drop=True), dict(PS=(550, 10), S2=(300, 6))), base)
    X.line('лише PS 10 × $550', E.ev(C[C.k == 'PS'].reset_index(drop=True), dict(PS=(550, 10))), base)
    mix = dict(E.MIX); mix['S2'] = (300, 6)
    X.line('чинний набір + HS 6 × $300 (довідково, застава понад 90% рахунку)', E.ev(CH, mix), base)


if __name__ == '__main__':
    main()
