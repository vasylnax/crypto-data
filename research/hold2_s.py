"""HOLD2-S (HYPOTHESES.md 18.12.2026 06:25): три правила з пошуку на двох мережах — з місцями, окремо й разом із наявними правилами; опис по мережах.
ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/hold2_s.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, ws2_search as W, rob_run as RB, dx_run as DX

INF = np.inf

if __name__ == '__main__':
    assert S.CG3
    fn = '/tmp/ws3/hold2_s.pkl'
    if os.path.exists(fn):
        CH = pd.read_pickle(fn)
    else:
        X, OL, OS, ci, t = W.load(); full = np.isfinite(OL).all(1) & np.isfinite(OS).all(1); del OL, OS; Z = np.load('/tmp/ws3/hold2.npz'); NF = np.load('/tmp/ws3/nf.npz'); names = np.array(S.all_names()); net = Z['net']
        ge = lambda v, th: np.nan_to_num(v, nan=-INF) >= th; le = lambda v, th: np.nan_to_num(v, nan=INF) <= th
        R = (('S2', -1, ge(X['toppos'], 2.2633979320526123) & ge(Z['d_whale'], 0.011685599572956562), (.5, 1e9, 720)),
             ('L19', 1, ge(NF['fsum24'], 0.030139999464154243) & le(Z['top1'], 0.2016770988702774), (.5, 1.0, 336)),
             ('L28', 1, le(Z['cex'], 0.060885000973939896) & ge(Z['d_cex'], 0.0075471000745892525), (.3, 2.0, 720)))
        rows = []
        for lab, side, m, (st, tp, hd) in R:
            idx = np.flatnonzero(full & m); tl = X['tail'][idx] > 0
            for c_ in np.unique(ci[idx]):
                t0, (h, l, c), P = DX.paths(int(c_))
                for k in np.flatnonzero(ci[idx] == c_):
                    r, jx = DX.dyn(h, l, c, P, int(t[idx[k]]) - t0, side, st, tp, hd, 0, 0, 0, S.COST, S.SLIP, bool(tl[k]))
                    if jx >= 0 and np.isfinite(r):
                        rows.append((lab, names[c_], int(t[idx[k]]), int(jx + t0), r, int(net[idx[k]])))
        CH = pd.DataFrame(rows, columns=['k', 's', 't', 'tx', 'r', 'net']); CH.to_pickle(fn)
    print('рядків-кандидатів:', CH.k.value_counts().to_dict()); C = pd.concat([RB.cands(), CH.drop(columns='net')], ignore_index=True)
    for k, side in (('S2', -1), ('L19', 1), ('L28', 1)):
        RB.CFG[k] = dict(usd=300, slots=6, lev=1, side=side)
        if k not in RB.PRIO:
            RB.PRIO.append(k)
    RB.CFG['PS'] = dict(RB.CFG['PS'], usd=300, slots=6); RB.CFG['CR'] = dict(RB.CFG['CR'], usd=300, slots=4); RB.CFG['LF'] = dict(RB.CFG['LF'], usd=150, slots=12)
    NET = {(k, s, t): n for k, s, t, n in zip(CH.k, CH.s, CH.t, CH.net)}

    def show(lab, use, split=None):
        res = []; nets = []
        for sd in range(5):
            T, _ = RB.run(C, use, (), sd); u = T.k.map(lambda k: RB.CFG[k]['usd']).values; pnl = T.r.values * u; y = np.where(T.t.values < S.T_Y2, 0, np.where(T.t.values < S.T_L, 1, 2)); o = np.argsort(T.tx.values); eq = np.cumsum(pnl[o])
            stp = {'S2': -.45, 'L19': -.45, 'L28': -.28}.get(use[-1], -.45)
            res.append([(y == k).sum() for k in range(3)] + [pnl[y == k].sum() for k in range(3)] + [(np.maximum.accumulate(eq) - eq).max(), T.r.mean() * 100, (T.r <= stp).mean() * 100, T.s.nunique()])
            if split:
                g = T[T.k == split]; nn = np.array([NET.get((split, s, t), 0) for s, t in zip(g.s, g.t)]); nets.append([(nn == 1).sum(), g.r.values[nn == 1].mean() * 100 if (nn == 1).any() else np.nan, (nn == 2).sum(), g.r.values[nn == 2].mean() * 100 if (nn == 2).any() else np.nan])
        m = np.median(np.array(res, float), 0); print('%-22s угод %3.0f / %3.0f / %3.0f | $ %+6.0f / %+6.0f / %+6.0f | просадка $%4.0f | на угоду %+5.1f%%, стопів %2.0f%% | монет %3.0f' % (lab, *m))
        if split:
            q = np.nanmedian(np.array(nets, float), 0); print('     по мережах: Ethereum угод %3.0f, на угоду %+5.1f%% | BNB Chain угод %3.0f, на угоду %+5.1f%%' % tuple(q))
        return m

    for k in ('S2', 'L19', 'L28'):
        show(k + ' окремо', [k], split=k)
    b = show('PS + CR', ['PS', 'CR']); m = show('PS + CR + S2', ['PS', 'CR', 'S2']); print('     додає: $ %+5.0f / %+5.0f / %+5.0f' % tuple(m[3:6] - b[3:6]))
    b = show('L1 + LF', ['L1', 'LF'])
    for k in ('L19', 'L28'):
        m = show('L1 + LF + ' + k, ['L1', 'LF', k]); print('     додає: $ %+5.0f / %+5.0f / %+5.0f' % tuple(m[3:6] - b[3:6]))
    for k in ('S2', 'L19', 'L28'):                            # без місць: усі рядки-кандидати по мережах (з проріджуванням не рахуємо — лише опис)
        g = CH[CH.k == k]; print('%-4s усі рядки: Ethereum n %5d, %+5.2f%% | BNB Chain n %5d, %+5.2f%%' % (k, (g.net == 1).sum(), g.r[g.net == 1].mean() * 100, (g.net == 2).sum(), g.r[g.net == 2].mean() * 100))
