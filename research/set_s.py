"""Перевірка з місцями для правил пошуку (спільний скрипт для наборів ознак): 6 × $300, окремо й разом із наявними правилами того ж боку, опис по мережах.
SET_S=nam SET_IDX=6,10,22 ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/set_s.py   (номери — як у журналі пошуку, з 1; лише виходи «стоп / тейк / строк»)"""
import os, sys, pickle, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, ws2_search as W, rob_run as RB, dx_run as DX

if __name__ == '__main__':
    assert S.CG3
    SET = os.environ['SET_S']; want = [int(x) for x in os.environ['SET_IDX'].split(',')]; P = pickle.load(open('/tmp/ws3/%s.pkl' % SET, 'rb')); C0 = P['C']
    X, OL, OS, ci, t = W.load(); full = np.isfinite(OL).all(1) & np.isfinite(OS).all(1); del OL, OS; Z = np.load('/tmp/ws3/%s.npz' % SET); src = [np.load('/tmp/ws3/%s.npz' % k) for k in ('nf', 'nf2')]; names = np.array(S.all_names())
    net = Z['net'] if 'net' in Z.files else np.zeros(len(t), np.int8)
    def col(f):
        if f in X:
            return X[f]
        if f in Z.files:
            return Z[f]
        for z in src:
            if f in z.files:
                return z[f]
        raise KeyError(f)
    rows = []; meta = {}
    for k in want:
        r = P['sel'][k - 1]; side, e = r['side'], r['e']; ST, TP = (S.L_ST, S.L_TP) if side > 0 else (S.S_ST, S.S_TP); nH = len(S.HOLDS); assert e < len(ST) * len(TP) * nH, 'трейлінг тут не рахується'
        st, tp, hd = float(ST[e // (len(TP) * nH)]), float(TP[(e // nH) % len(TP)]), int(S.HOLDS[e % nH]); rule = [C0[a] for a in r['rule']]; lab = '%s%d' % (SET[:1].upper(), k); meta[lab] = (side, st)
        print('%s: %s | %s | %s' % (lab, 'ЛОНГ' if side > 0 else 'ШОРТ', ' & '.join('%s %s %.4g' % x for x in rule), S.exit_names(side)[e]))
        m = full.copy()
        for f, op, th in rule:
            x = col(f); m &= (np.nan_to_num(x, nan=np.inf) <= th) if op == '<=' else (np.nan_to_num(x, nan=-np.inf) >= th)
        idx = np.flatnonzero(m); tl = X['tail'][idx] > 0
        for c_ in np.unique(ci[idx]):
            t0, (h, l, c), Pp = DX.paths(int(c_))
            for j in np.flatnonzero(ci[idx] == c_):
                rr, jx = DX.dyn(h, l, c, Pp, int(t[idx[j]]) - t0, side, st, tp, hd, 0, 0, 0, S.COST, S.SLIP, bool(tl[j]))
                if jx >= 0 and np.isfinite(rr):
                    rows.append((lab, names[c_], int(t[idx[j]]), int(jx + t0), rr, int(net[idx[j]])))
    CH = pd.DataFrame(rows, columns=['k', 's', 't', 'tx', 'r', 'net']); print('рядків-кандидатів:', CH.k.value_counts().to_dict()); C = pd.concat([RB.cands(), CH.drop(columns='net')], ignore_index=True)
    for lab, (side, st) in meta.items():
        RB.CFG[lab] = dict(usd=300, slots=6, lev=1, side=side); RB.PRIO.append(lab)
    RB.CFG['PS'] = dict(RB.CFG['PS'], usd=300, slots=6); RB.CFG['CR'] = dict(RB.CFG['CR'], usd=300, slots=4); RB.CFG['LF'] = dict(RB.CFG['LF'], usd=150, slots=12)
    NET = {(k, s, tt): n for k, s, tt, n in zip(CH.k, CH.s, CH.t, CH.net)}
    def show(lab, use, split=None):
        res = []; nets = []
        for sd in range(5):
            T, _ = RB.run(C, use, (), sd); u = T.k.map(lambda k: RB.CFG[k]['usd']).values; pnl = T.r.values * u; y = np.where(T.t.values < S.T_Y2, 0, np.where(T.t.values < S.T_L, 1, 2)); o = np.argsort(T.tx.values); eq = np.cumsum(pnl[o])
            res.append([(y == k).sum() for k in range(3)] + [pnl[y == k].sum() for k in range(3)] + [(np.maximum.accumulate(eq) - eq).max(), T.r.mean() * 100, (T.r > 0).mean() * 100, T.s.nunique()])
            if split:
                g = T[T.k == split]; nn = np.array([NET.get((split, s, tt), 0) for s, tt in zip(g.s, g.t)]); nets.append([(nn == 1).sum(), g.r.values[nn == 1].mean() * 100 if (nn == 1).any() else np.nan, (nn == 2).sum(), g.r.values[nn == 2].mean() * 100 if (nn == 2).any() else np.nan])
        m = np.median(np.array(res, float), 0); print('%-22s угод %3.0f / %3.0f / %3.0f | $ %+6.0f / %+6.0f / %+6.0f | просадка $%4.0f | на угоду %+5.1f%%, плюсових %2.0f%% | монет %3.0f' % (lab, *m))
        if split:
            q = np.nanmedian(np.array(nets, float), 0); print('     по мережах: Ethereum угод %3.0f, на угоду %+5.1f%% | BNB Chain угод %3.0f, на угоду %+5.1f%%' % tuple(q))
        return m
    for lab in meta:
        show(lab + ' окремо', [lab], split=lab)
    bs = show('PS + CR', ['PS', 'CR']); bl = show('L1 + LF', ['L1', 'LF'])
    for lab, (side, st) in meta.items():
        base, b = (['PS', 'CR'], bs) if side < 0 else (['L1', 'LF'], bl); m = show(' + '.join(base) + ' + ' + lab, base + [lab]); print('     додає: $ %+5.0f / %+5.0f / %+5.0f' % tuple(m[3:6] - b[3:6]))
    sh = [lab for lab, (side, st) in meta.items() if side < 0]
    if len(sh) > 1:
        m = show('PS + CR + ' + ' + '.join(sh), ['PS', 'CR'] + sh); print('     разом додають: $ %+5.0f / %+5.0f / %+5.0f' % tuple(m[3:6] - bs[3:6]))
