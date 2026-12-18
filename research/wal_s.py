"""WAL-S (HYPOTHESES.md 18.12.2026, WAL): два правила з пошуку WAL — з місцями, окремо й разом із наявними правилами; опис по мережах.
ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/wal_s.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, ws2_search as W, rob_run as RB, dx_run as DX

INF = np.inf


def trail_exit(h, l, c, i, tr, hold):
    """Година виходу лонгу з трейлінгом (як у st_lib.cube): рівень від максимуму попередніх годин; година закрилась нижче рівня від нового максимуму — вихід за закриттям."""
    e = c[i]; ext = e; N = len(c); last = min(i + hold, N - 1)
    for j in range(i + 1, last + 1):
        if not (h[j] > 0) or not (l[j] > 0):
            continue
        if l[j] <= ext * (1 - tr):
            return j
        ext = max(ext, h[j])
        if c[j] > 0 and c[j] <= ext * (1 - tr):
            return j
    return last


if __name__ == '__main__':
    assert S.CG3
    fn = '/tmp/ws3/wal_s.pkl'
    if os.path.exists(fn):
        CH = pd.read_pickle(fn)
    else:
        X, OL, OS, ci, t = W.load(); full = np.isfinite(OL).all(1) & np.isfinite(OS).all(1); Z = np.load('/tmp/ws3/wal.npz'); names = np.array(S.all_names()); net = Z['net']
        src = [np.load('/tmp/ws3/%s.npz' % k) for k in ('nf', 'nf2')]
        def col(f):
            if f in X:
                return X[f]
            for z in src:
                if f in z.files:
                    return z[f]
            raise KeyError(f)
        ge = lambda v, th: np.nan_to_num(v, nan=-INF) >= th; le = lambda v, th: np.nan_to_num(v, nan=INF) <= th
        e28 = list(S.exit_names(1)).index('трейлінг 40% / 30 діб'); rows = []
        m = full & le(col('spot_rel'), 0.44298502802848816) & ge(Z['ser_sh'], 0.015644900500774384); idx = np.flatnonzero(m); tl = X['tail'][idx] > 0          # W11 шорт: стоп 50 / тейк 30 / 30 діб
        for c_ in np.unique(ci[idx]):
            t0, (h, l, c), P = DX.paths(int(c_))
            for k in np.flatnonzero(ci[idx] == c_):
                r, jx = DX.dyn(h, l, c, P, int(t[idx[k]]) - t0, -1, .5, .3, 720, 0, 0, 0, S.COST, S.SLIP, bool(tl[k]))
                if jx >= 0 and np.isfinite(r):
                    rows.append(('W11', names[c_], int(t[idx[k]]), int(jx + t0), r, int(net[idx[k]])))
        m = full & ge(col('nospot'), 1.0) & ge(Z['ser_sh'], 0.00930089969187975); idx = np.flatnonzero(m)                                                # W28 лонг: трейлінг 40% / 30 діб (результат — із панелі, година виходу — окремо)
        for c_ in np.unique(ci[idx]):
            t0, (h, l, c), P = DX.paths(int(c_))
            for k in np.flatnonzero(ci[idx] == c_):
                i = int(t[idx[k]]) - t0; r = float(OL[idx[k], e28])
                if 0 <= i < len(c) and c[i] > 0 and np.isfinite(r):
                    rows.append(('W28', names[c_], int(t[idx[k]]), int(trail_exit(h, l, c, i, .40, 720) + t0), r, int(net[idx[k]])))
        CH = pd.DataFrame(rows, columns=['k', 's', 't', 'tx', 'r', 'net']); CH.to_pickle(fn)
    print('рядків-кандидатів:', CH.k.value_counts().to_dict()); C = pd.concat([RB.cands(), CH.drop(columns='net')], ignore_index=True)
    for k, side in (('W11', -1), ('W28', 1)):
        RB.CFG[k] = dict(usd=300, slots=6, lev=1, side=side)
        if k not in RB.PRIO:
            RB.PRIO.append(k)
    RB.CFG['PS'] = dict(RB.CFG['PS'], usd=300, slots=6); RB.CFG['CR'] = dict(RB.CFG['CR'], usd=300, slots=4); RB.CFG['LF'] = dict(RB.CFG['LF'], usd=150, slots=12)
    NET = {(k, s, t): n for k, s, t, n in zip(CH.k, CH.s, CH.t, CH.net)}

    def show(lab, use, split=None):
        res = []; nets = []
        for sd in range(5):
            T, _ = RB.run(C, use, (), sd); u = T.k.map(lambda k: RB.CFG[k]['usd']).values; pnl = T.r.values * u; y = np.where(T.t.values < S.T_Y2, 0, np.where(T.t.values < S.T_L, 1, 2)); o = np.argsort(T.tx.values); eq = np.cumsum(pnl[o])
            res.append([(y == k).sum() for k in range(3)] + [pnl[y == k].sum() for k in range(3)] + [(np.maximum.accumulate(eq) - eq).max(), T.r.mean() * 100, (T.r > 0).mean() * 100, T.s.nunique()])
            if split:
                g = T[T.k == split]; nn = np.array([NET.get((split, s, t), 0) for s, t in zip(g.s, g.t)]); nets.append([(nn == 1).sum(), g.r.values[nn == 1].mean() * 100 if (nn == 1).any() else np.nan, (nn == 2).sum(), g.r.values[nn == 2].mean() * 100 if (nn == 2).any() else np.nan])
        m = np.median(np.array(res, float), 0); print('%-22s угод %3.0f / %3.0f / %3.0f | $ %+6.0f / %+6.0f / %+6.0f | просадка $%4.0f | на угоду %+5.1f%%, плюсових %2.0f%% | монет %3.0f' % (lab, *m))
        if split:
            q = np.nanmedian(np.array(nets, float), 0); print('     по мережах: Ethereum угод %3.0f, на угоду %+5.1f%% | BNB Chain угод %3.0f, на угоду %+5.1f%%' % tuple(q))
        return m

    for k in ('W11', 'W28'):
        show(k + ' окремо', [k], split=k)
    b = show('PS + CR', ['PS', 'CR']); m = show('PS + CR + W11', ['PS', 'CR', 'W11']); print('     додає: $ %+5.0f / %+5.0f / %+5.0f' % tuple(m[3:6] - b[3:6]))
    b = show('L1 + LF', ['L1', 'LF']); m = show('L1 + LF + W28', ['L1', 'LF', 'W28']); print('     додає: $ %+5.0f / %+5.0f / %+5.0f' % tuple(m[3:6] - b[3:6]))
