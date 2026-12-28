"""EXA (HYPOTHESES.md 29.12.2026): перебір виходів (стоп / тейк / строк) для L1, LF, PS, CR — вибір на навчанні, перевірка на останньому році.
ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/exa_run.py"""
import os, sys, itertools, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, rob_run as RB, dx_run as DX, ent_run as E, exc_run as X

NT = 1e9
RULES = {  # правило: (бік, сума, місця, база (стоп, тейк, год), сітка стопів, тейків, строків у годинах)
    'L1': (1, 750, 8, (.30, 1.0, 720), (.25, .30, .34, .40, .50), (.5, .7, 1.0, 1.5), (720,)),
    'LF': (1, 150, 16, (.50, 1.0, 720), (.30, .40, .50, .60), (.3, .5, 1.0, 1.5, NT), (336, 720)),
    'PS': (-1, 550, 10, (.50, .15, 336), (.30, .50, .70), (.10, .15, .20, .30), (168, 336, 720)),
    'CR': (-1, 300, 6, (.50, .50, 720), (.30, .50), (.15, .30, .50, NT), (336, 720)),
}
lab = lambda c: 'стоп %d%% / %s / %d діб' % (c[0] * 100, 'без тейка' if c[1] >= NT else 'тейк %d%%' % (c[1] * 100), c[2] // 24)


def alt(Ck, side, st, tp, hd, paths):
    r2 = np.full(len(Ck), np.nan); tx2 = Ck.tx.values.copy()
    for s, g in Ck.groupby('s'):
        t0, (h, l, c), P = paths[s]
        for i_row, t in zip(g.index, g.t.values):
            r, jx = DX.dyn(h, l, c, P, int(t) - t0, side, st, tp, hd, 0, 0., 0., S.COST, S.SLIP, True)
            if jx >= 0 and np.isfinite(r):
                r2[i_row] = r; tx2[i_row] = jx + t0
    C2 = Ck.copy(); C2['r'] = r2; C2['tx'] = tx2
    return C2[np.isfinite(r2)].reset_index(drop=True)


def solo(Ck, k, usd, slots, seeds=(0, 1, 2)):
    RB.CFG[k]['usd'] = usd; RB.CFG[k]['slots'] = slots; res = []
    for sd in seeds:
        T, _ = RB.run(Ck, [k], (k,) if k in ('L1', 'LF') else (), sd); pnl = T.r.values * usd; trn = T.t.values < S.T_L; o = np.argsort(T.tx.values)
        def dd(mask):
            e = np.cumsum(pnl[o][mask[o]]); return float((np.maximum.accumulate(e) - e).max()) if len(e) else 0.0
        res.append([pnl[trn].sum(), pnl[~trn].sum(), dd(trn), dd(np.ones(len(T), bool)), len(T), T.r.mean() * 100, (T.r > 0).mean() * 100])
    return np.median(np.array(res), 0)


def main():
    assert S.CG3
    C0 = E.prep(); C0['m'] = 1.0; C0 = C0[['k', 's', 't', 'tx', 'r', 'm']].copy()
    CR = RB.cands(); CR = CR[CR.k == 'CR'][['k', 's', 't', 'tx', 'r']].copy(); CR['m'] = 1.0
    ALL = pd.concat([C0, CR], ignore_index=True); names = {s: i for i, s in enumerate(S.all_names())}
    paths = {s: DX.paths(names[s]) for s in ALL.s.unique()}
    base_set = E.ev(C0, E.MIX); chosen = {}
    for k, (side, usd, slots, b0, SS, TT, HH) in RULES.items():
        Ck = ALL[ALL.k == k].reset_index(drop=True); grid = list(itertools.product(SS, TT, HH)); R = {}
        for c in grid:
            R[c] = solo(alt(Ck, side, c[0], c[1], c[2], paths), k, usd, slots)
        b = R[b0]
        ok = [c for c in grid if R[c][2] <= b[2] * 1.1]
        best = max(ok, key=lambda c: R[c][0]); q = R[best]
        def neigh(c):
            out = []
            for ax, vals in enumerate((SS, TT, HH)):
                i = vals.index(c[ax])
                for j in (i - 1, i + 1):
                    if 0 <= j < len(vals):
                        n = list(c); n[ax] = vals[j]; out.append(tuple(n))
            return out
        nb = neigh(best); good = sum(R[n][0] >= b[0] for n in nb)
        passed = best != b0 and q[1] > b[1]
        print('\n%s (%d × $%d), клітинок %d' % (k, slots, usd, len(grid)))
        print('  база   %-34s навчання %+7.0f$ (просадка $%4.0f) | останній рік %+7.0f$ | угод %4.0f, на угоду %+5.1f%%, плюсових %2.0f%%' % (lab(b0), b[0], b[2], b[1], b[4], b[5], b[6]))
        print('  вибір  %-34s навчання %+7.0f$ (просадка $%4.0f) | останній рік %+7.0f$ | угод %4.0f, на угоду %+5.1f%%, плюсових %2.0f%% | сусідів не гірших за базу на навчанні: %d із %d → %s' % (
            lab(best), q[0], q[2], q[1], q[4], q[5], q[6], good, len(nb), 'вихід уже найкращий' if best == b0 else ('ЗАРАХОВАНО (останній рік кращий за базу)' if passed else 'НЕ зараховано (останній рік не кращий)')))
        top = sorted(grid, key=lambda c: -R[c][0])[:5]
        print('  п\'ять найкращих на навчанні: ' + '; '.join('%s: %+.0f / %+.0f' % (lab(c), R[c][0], R[c][1]) for c in top))
        byly = sorted(grid, key=lambda c: -(R[c][0] + R[c][1]))[:3]
        print('  довідково найкращі за всю історію: ' + '; '.join('%s: %+.0f' % (lab(c), R[c][0] + R[c][1]) for c in byly))
        if passed:
            chosen[k] = best
    print('\nНАБІР (рахунок $12.9 тис.; медіана 5 прогонів)'); X.line('P0 чинний набір', base_set)
    for k, c in chosen.items():
        side = RULES[k][0]
        if k == 'CR':
            continue
        Ck = alt(ALL[ALL.k == k].reset_index(drop=True), side, c[0], c[1], c[2], paths); C2 = pd.concat([C0[C0.k != k], Ck], ignore_index=True)
        X.line('P0, але %s: %s' % (k, lab(c)), E.ev(C2, E.MIX), base_set)
    live = [k for k in chosen if k != 'CR']
    if len(live) > 1:
        C2 = C0.copy()
        for k in live:
            c = chosen[k]; C2 = pd.concat([C2[C2.k != k], alt(ALL[ALL.k == k].reset_index(drop=True), RULES[k][0], c[0], c[1], c[2], paths)], ignore_index=True)
        X.line('P0 з усіма зарахованими виходами (%s)' % ', '.join(live), E.ev(C2, E.MIX), base_set)


if __name__ == '__main__':
    main()
