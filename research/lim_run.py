"""LIM (HYPOTHESES.md 29.12.2026): вхід лімітною заявкою на X% вигідніше за ціну сигналу (вікно W год) замість ринку — L1, LF, PS.
ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/lim_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
from numba import njit
import st_lib as S, rob_run as RB, dx_run as DX, ent_run as E, exc_run as X, exa_run as A

RULES = {'L1': (1, 750, 8, (.30, 1.0, 720)), 'LF': (1, 150, 16, (.50, 1.0, 720)), 'PS': (-1, 550, 10, (.50, .15, 336))}
GRID = [(x, w, False) for x in (.02, .05, .08) for w in (24, 72)] + [(.05, 24, True)]
lab = lambda g: 'лімітка %d%%, %d год%s' % (g[0] * 100, g[1], ', інакше по ринку' if g[2] else '')


@njit(cache=True)
def simlim(h, l, c, P, i, side, x, w, fb, st, tp, hd, COST, SLIP):
    """Повертає (результат, година виходу, година входу); вхід: лімітка за c[i]·(1 ∓ x) у годинах i+1…i+w; fb — якщо не налилось, вхід за c[i+w]."""
    N = len(c); e0 = c[i]
    if not (e0 > 0):
        return np.nan, -1, -1
    lv = e0 * (1 - x) if side > 0 else e0 * (1 + x); jf = -1; e = lv
    for j in range(i + 1, min(i + w, N - 1) + 1):
        if h[j] > 0 and l[j] > 0 and ((side > 0 and l[j] <= lv) or (side < 0 and h[j] >= lv)):
            jf = j; break
    inhour = True
    if jf < 0:
        if not fb or i + w >= N - 1 or not (c[i + w] > 0):
            return np.nan, -1, -1
        jf = i + w; e = c[jf]; inhour = False
    P0 = P[jf]; last = min(jf + hd, N - 1)
    j = jf if inhour else jf + 1
    while j <= last:
        hj = h[j]; lj = l[j]
        if hj > 0 and lj > 0:
            adv = 1 - lj / e if side > 0 else hj / e - 1; fav = hj / e - 1 if side > 0 else 1 - lj / e
            if adv >= st:
                return -st - SLIP - COST - side * (P[j] - P0), j, jf
            if fav >= tp and not (inhour and j == jf):
                return tp - COST - side * (P[j] - P0), j, jf
        j += 1
    cl = c[last]
    if not (cl > 0):
        return np.nan, -1, -1
    return side * (cl / e - 1) - COST - side * (P[last] - P0), last, jf


def alt(Ck, side, g, ex, paths):
    x, w, fb = g; st, tp, hd = ex; rows = []
    for s, q in Ck.groupby('s'):
        t0, (h, l, c), P = paths[s]
        for t in q.t.values:
            r, jx, jf = simlim(h, l, c, P, int(t) - t0, side, x, w, fb, st, tp, hd, S.COST, S.SLIP)
            if jx >= 0 and np.isfinite(r):
                rows.append((Ck.k.iloc[0], s, jf + t0, jx + t0, r, 1.0, int(t)))
    D = pd.DataFrame(rows, columns=['k', 's', 't', 'tx', 'r', 'm', 'tsig']).sort_values(['s', 't', 'tsig']).drop_duplicates(['s', 't'], keep='first')
    return D.drop(columns='tsig').reset_index(drop=True), len(rows) / max(len(Ck), 1)


def main():
    assert S.CG3
    C0 = E.prep(); C0['m'] = 1.0; C0 = C0[['k', 's', 't', 'tx', 'r', 'm']].copy(); names = {s: i for i, s in enumerate(S.all_names())}
    paths = {s: DX.paths(names[s]) for s in C0.s.unique()}; base_set = E.ev(C0, E.MIX); chosen = {}
    for k, (side, usd, slots, ex) in RULES.items():
        Ck = C0[C0.k == k].reset_index(drop=True); b = A.solo(Ck, k, usd, slots); R = {}; FILL = {}
        for g in GRID:
            C2, fill = alt(Ck, side, g, ex, paths); R[g] = A.solo(C2, k, usd, slots); FILL[g] = fill
        print('\n%s (%d × $%d)' % (k, slots, usd))
        print('  по ринку (база)                          навчання %+7.0f$ (просадка $%4.0f) | останній рік %+7.0f$ | угод %4.0f, на угоду %+5.1f%%, плюсових %2.0f%%' % (b[0], b[2], b[1], b[4], b[5], b[6]))
        for g in GRID:
            q = R[g]; print('  %-40s навчання %+7.0f$ (просадка $%4.0f) | останній рік %+7.0f$ | угод %4.0f, на угоду %+5.1f%%, плюсових %2.0f%% | налилось %2.0f%% заявок' % (lab(g), q[0], q[2], q[1], q[4], q[5], q[6], 100 * FILL[g]))
        ok = [g for g in GRID if R[g][2] <= b[2] * 1.1]; best = max(ok, key=lambda g: R[g][0]) if ok else None
        if best is None or R[best][0] <= b[0]:
            print('  ВИБІР НА НАВЧАННІ: по ринку — вхід уже найкращий')
        else:
            passed = R[best][1] > b[1]
            print('  ВИБІР НА НАВЧАННІ: %s → %s' % (lab(best), 'ЗАРАХОВАНО (останній рік кращий за базу)' if passed else 'НЕ зараховано (останній рік не кращий: %+.0f проти %+.0f)' % (R[best][1], b[1])))
            if passed:
                chosen[k] = best
    print('\nНАБІР (рахунок $12.9 тис.; медіана 5 прогонів)'); X.line('P0 чинний набір', base_set)
    for k, g in chosen.items():
        side, usd, slots, ex = RULES[k]; C2, _ = alt(C0[C0.k == k].reset_index(drop=True), side, g, ex, paths)
        X.line('P0, але %s: %s' % (k, lab(g)), E.ev(pd.concat([C0[C0.k != k], C2], ignore_index=True), E.MIX), base_set)
    if len(chosen) > 1:
        C2 = C0.copy()
        for k, g in chosen.items():
            side, usd, slots, ex = RULES[k]; a, _ = alt(C0[C0.k == k].reset_index(drop=True), side, g, ex, paths); C2 = pd.concat([C2[C2.k != k], a], ignore_index=True)
        X.line('P0 з усіма зарахованими входами (%s)' % ', '.join(chosen), E.ev(C2, E.MIX), base_set)


if __name__ == '__main__':
    main()
