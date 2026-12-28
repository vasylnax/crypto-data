"""HSX (HYPOTHESES.md 29.12.2026): чи можна вдосконалити HS (S2) виходами. Умови входу без змін.
Спершу research/hold_prep.py і research/hold2_build.py. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/hsx_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, ws2_search as W, rob_run as RB, dx_run as DX

INF = np.inf
EXITS = [('база: без тейка, стоп 50%, 30 діб', .5, 1e9, 720), ('E1: тейк 15%, стоп 50%, 14 діб', .5, .15, 336), ('E2: тейк 30%, стоп 50%, 30 діб', .5, .30, 720),
         ('E3: тейк 50%, стоп 50%, 30 діб', .5, .50, 720), ('E4: тейк 30%, стоп 30%, 30 діб', .3, .30, 720), ('E5: без тейка, стоп 50%, 14 діб', .5, 1e9, 336)]


def main():
    assert S.CG3
    X, OL, OS, ci, t = W.load(); full = np.isfinite(OL).all(1) & np.isfinite(OS).all(1); del OL, OS; Z = np.load('/tmp/ws3/hold2.npz'); names = np.array(S.all_names()); net = Z['net']
    ge = lambda v, th: np.nan_to_num(v, nan=-INF) >= th
    m = ge(X['toppos'], 2.2633979320526123) & ge(Z['d_whale'], 0.011685599572956562); idx = np.flatnonzero(full & m); tl = X['tail'][idx] > 0
    print('рядків-кандидатів S2: %d (Ethereum %d, BNB Chain %d), монет %d' % (len(idx), (net[idx] == 1).sum(), (net[idx] == 2).sum(), len(np.unique(ci[idx]))))
    P = {}
    for c_ in np.unique(ci[idx]):
        P[int(c_)] = DX.paths(int(c_))
    RB.CFG['S2'] = dict(usd=300, slots=6, lev=1, side=-1)
    if 'S2' not in RB.PRIO:
        RB.PRIO.append('S2')
    base = None
    for lab, st, tp, hd in EXITS:
        rows = []
        for k in range(len(idx)):
            c_ = int(ci[idx[k]]); t0, (h, l, c), Pf = P[c_]
            r, jx = DX.dyn(h, l, c, Pf, int(t[idx[k]]) - t0, -1, st, tp, hd, 0, 0, 0, S.COST, S.SLIP, bool(tl[k]))
            if jx >= 0 and np.isfinite(r):
                rows.append(('S2', names[c_], int(t[idx[k]]), int(jx + t0), r, int(net[idx[k]])))
        CH = pd.DataFrame(rows, columns=['k', 's', 't', 'tx', 'r', 'net']); NET = {(s, tt): n for s, tt, n in zip(CH.s, CH.t, CH.net)}; res = []
        for sd in range(5):
            T, _ = RB.run(CH.drop(columns='net'), ['S2'], (), sd); pnl = T.r.values * 300; y = np.where(T.t.values < S.T_Y2, 0, np.where(T.t.values < S.T_L, 1, 2)); o = np.argsort(T.tx.values); eq = np.cumsum(pnl[o])
            nn = np.array([NET.get((s, tt), 0) for s, tt in zip(T.s, T.t)]); days = ((T.tx - T.t) / 24).values
            res.append([len(T)] + [(y == k).sum() for k in range(3)] + [pnl[y == k].sum() for k in range(3)] + [(np.maximum.accumulate(eq) - eq).max(), T.r.mean() * 100, (T.r > 0).mean() * 100, (T.r <= -st + .05).mean() * 100, days.mean(), pnl.sum() / days.sum(),
                        (nn == 1).sum(), T.r.values[nn == 1].mean() * 100, (nn == 2).sum(), T.r.values[nn == 2].mean() * 100 if (nn == 2).any() else np.nan])
        q = np.nanmedian(np.array(res, float), 0)
        v = ''
        if base is None:
            base = q
        else:
            ok = (q[4] + q[5] > base[4] + base[5]) and (q[6] > base[6]) and (q[7] <= base[7] * 1.1) and (q[0] >= base[0])
            v = ' → КРАЩИЙ за базу' if ok else ' → не кращий'
        print('%-36s угод %3.0f (%2.0f / %2.0f / %2.0f) | $ %+6.0f / %+6.0f / %+6.0f = %+6.0f | просадка $%4.0f | на угоду %+5.1f%%, плюсових %2.0f%%, стопів %2.0f%% | тримали %.1f діб, $%.2f на добу місця | Ethereum %3.0f угод %+5.1f%%, BNB Chain %3.0f угод %+5.1f%%%s' % (
            lab, q[0], q[1], q[2], q[3], q[4], q[5], q[6], q[4] + q[5] + q[6], q[7], q[8], q[9], q[10], q[11], q[12], q[13], q[14], q[15], q[16], v))


if __name__ == '__main__':
    main()
