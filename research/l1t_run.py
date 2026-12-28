"""L1T (HYPOTHESES.md 29.12.2026): трейлінг після +100% замість тейка в L1.
ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/l1t_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, rob_run as RB, dx_run as DX, ent_run as E, exc_run as X

ST, TP, HD = 0.30, 1.0, 720
VARS = [(x, ext) for x in (0.20, 0.30, 0.40) for ext in (False, True)]


def trail(C, x, ext):
    names = {s: i for i, s in enumerate(S.all_names())}; m = (C.k == 'L1').values
    r2 = C.r.values.copy(); tx2 = C.tx.values.copy(); hit = np.zeros(len(C), bool); peakp = np.full(len(C), np.nan)
    for s, g in C[m].groupby('s'):
        ci = names[s]; t0, (h, l, c), P = DX.paths(ci); N = len(c)
        for i_row, t, tx in zip(g.index, g.t.values, g.tx.values):
            i = int(t) - t0; j0 = int(tx) - t0; e = c[i]
            if not (0 < j0 < N) or not (e > 0):
                continue
            if not ((h[j0] / e - 1 >= TP) and (1 - l[j0] / e < ST)):
                continue
            hit[i_row] = True; peak = e * (1 + TP); last = min((j0 + HD) if ext else (i + HD), N - 1); P0 = P[i + 1]
            px = None; jx = last
            for j in range(j0 + 1, last + 1):
                hj, lj = h[j], l[j]
                if hj > 0 and lj > 0:
                    newp = max(peak, hj)
                    if lj <= newp * (1 - x):
                        lv = peak * (1 - x) if lj <= peak * (1 - x) else newp * (1 - x)
                        px = lv; jx = j; peak = newp; break
                    peak = newp
            if px is None:
                px = c[jx] if c[jx] > 0 else e * (1 + TP) * (1 - x); slip = 0.0
            else:
                slip = S.SLIP
            r2[i_row] = px / e - 1 - slip - S.COST - (P[jx] - P0); tx2[i_row] = jx + t0; peakp[i_row] = peak / e - 1
    C2 = C.copy(); C2['r'] = r2; C2['tx'] = tx2; C2['hit'] = hit; C2['peak'] = peakp
    return C2


def main():
    assert S.CG3
    C = E.prep(); C['m'] = 1.0; C = C[['k', 's', 't', 'tx', 'r', 'm']].copy()
    base = E.ev(C, E.MIX)
    old = RB.CFG['L1']['slots']; RB.CFG['L1']['slots'] = 10 ** 6; T0, _ = RB.run(C, ['L1'], (), 0); RB.CFG['L1']['slots'] = old
    print('L1 без місць: угод %d, на угоду %+.2f%%' % (len(T0), 100 * T0.r.mean()))
    ALT = {}
    for x, ext in VARS:
        lab = 'трейлінг %d%%, %s' % (x * 100, 'ще 30 діб від +100%' if ext else 'ті самі 30 діб'); C2 = trail(C, x, ext); ALT[lab] = C2
        K = C2[C2.k == 'L1'].drop_duplicates(['s', 't']).set_index(['s', 't']); q = K.reindex(pd.MultiIndex.from_arrays([T0.s, T0.t])); hit = q.hit.values.astype(bool); r = q.r.values[hit]; trn = T0.t.values < S.T_L
        print('  %-36s дійшли до +100%%: %d із %d | їхній вихід: середній %+6.1f%% (навчання %+6.1f%%, останній рік %+6.1f%%), медіана %+6.1f%% | гірше за +100%%: %2.0f%% | від +150%%: %2.0f%% | від +200%%: %2.0f%% | найкраща %+.0f%% | тримали після +100%%: %.1f діб | L1 на угоду: %+.2f%%' % (
            lab, hit.sum(), len(T0), 100 * r.mean(), 100 * q.r.values[hit & trn].mean(), 100 * q.r.values[hit & ~trn].mean(), 100 * np.median(r), 100 * (r < 0.97).mean(), 100 * (r >= 1.5).mean(), 100 * (r >= 2.0).mean(), 100 * r.max(), (q.tx.values[hit] - T0.tx.values[hit]).mean() / 24, 100 * q.r.values.mean()))
    print('\nдолари з місцями (рахунок $12.9 тис.; медіана 5 прогонів)')
    X.line('P0 чинний набір', base)
    for lab, C2 in ALT.items():
        X.line('P0, але L1: ' + lab, E.ev(C2[['k', 's', 't', 'tx', 'r', 'm']], E.MIX), base)


if __name__ == '__main__':
    main()
