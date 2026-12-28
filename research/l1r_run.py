"""L1R (HYPOTHESES.md 28.12.2026): повторний вхід L1 одразу після тейка — на закритті години тейка, та сама сума, те саме місце.
ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/l1r_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, rob_run as RB, dx_run as DX, ent_run as E, exc_run as X

ST, TP, HD = 0.30, 1.0, 720
VARS = [('R1', None, 'R1 повторний вхід завжди'), ('R2', 'core', 'R2 лише якщо OI/кап >= 0.40'), ('R3', 'all', 'R3 лише якщо всі умови L1')]


def chain(C, CS, kind):
    """Для кандидатів L1: якщо база закрилась тейком — додати до результату повторну угоду (до двох повторів). Повертає C2 і список повторних угод."""
    names = {s: i for i, s in enumerate(S.all_names())}; m = (C.k == 'L1').values
    r2 = C.r.values.copy(); tx2 = C.tx.values.copy(); nre = np.zeros(len(C), int); rows = []
    cs = CS[('L1', kind)] if kind else None
    for s, g in C[m].groupby('s'):
        ci = names[s]; t0, (h, l, c), P = DX.paths(ci); ok = cs.get(ci, set()) if cs is not None else None; N = len(c)
        for i_row, t, tx in zip(g.index, g.t.values, g.tx.values):
            i = int(t) - t0; j = int(tx) - t0; e = c[i]
            for rep in range(2):
                if not (0 < j < N) or not (e > 0):
                    break
                took = (h[j] / e - 1 >= TP) and (1 - l[j] / e < ST)
                if not took:
                    break
                if ok is not None and (j + t0) not in ok:
                    break
                r, jx = DX.dyn(h, l, c, P, j, 1, ST, TP, HD, 0, 0., 0., S.COST, S.SLIP, True)
                if not np.isfinite(r) or jx <= j:
                    break
                rows.append((s, j + t0, jx + t0, r, rep + 1, i_row))
                r2[i_row] += r; tx2[i_row] = jx + t0; nre[i_row] += 1
                i, e, j = j, c[j], jx
    C2 = C.copy(); C2['r'] = r2; C2['tx'] = tx2; C2['nre'] = nre
    return C2, pd.DataFrame(rows, columns=['s', 't', 'tx', 'r', 'rep', 'row'])


def main():
    assert S.CG3
    C = E.prep(); C['m'] = 1.0; C = C[['k', 's', 't', 'tx', 'r', 'm']].copy(); CS = X.cond_sets()
    base = E.ev(C, E.MIX)
    old = RB.CFG['L1']['slots']; RB.CFG['L1']['slots'] = 10 ** 6; T0, _ = RB.run(C, ['L1'], (), 0); RB.CFG['L1']['slots'] = old
    print('L1 без місць: угод %d, на угоду %+.2f%%' % (len(T0), 100 * T0.r.mean()))
    ALT = {}
    for code, kind, lab in VARS:
        C2, R = chain(C, CS, kind); ALT[code] = C2
        key = C2[C2.k == 'L1'].drop_duplicates(['s', 't']).set_index(['s', 't']); x = key.reindex(pd.MultiIndex.from_arrays([T0.s, T0.t]))
        # повторні угоди тих входів, що реально беруться без місць
        rowmap = dict(zip(zip(C.s.values, C.t.values), C.index.values)); rows = {rowmap[(s, t)] for s, t in zip(T0.s.values, T0.t.values)}
        Rr = R[R.row.isin(rows)]; trn = Rr.t.values < S.T_L
        tk = (Rr.r > TP - 0.1).mean() if len(Rr) else np.nan; sp = (Rr.r < -ST + 0.05).mean() if len(Rr) else np.nan
        print('  %-32s тейків у базі з повтором %3d із %d угод | повторних угод %3d (навчання %d, останній рік %d) | на повторну угоду %+6.2f%% (навчання %+6.2f%%, останній рік %+6.2f%%) | тейків %2.0f%%, стопів %2.0f%% | L1 на угоду разом із повторами: %+.2f%%' % (
            lab, int((x.nre.values > 0).sum()), len(T0), len(Rr), trn.sum(), (~trn).sum(), 100 * Rr.r.mean() if len(Rr) else np.nan, 100 * Rr.r[trn].mean() if trn.any() else np.nan, 100 * Rr.r[~trn].mean() if (~trn).any() else np.nan, 100 * tk, 100 * sp, 100 * x.r.values.mean()))
    print('\nдолари з місцями (рахунок $12.9 тис.; медіана 5 прогонів)')
    X.line('P0 чинний набір', base)
    for code, kind, lab in VARS:
        X.line('P0 + ' + lab, E.ev(ALT[code][['k', 's', 't', 'tx', 'r', 'm']], E.MIX), base)


if __name__ == '__main__':
    main()
