"""L1D (HYPOTHESES.md 21.12.2026): L1 без звичайного стопа, докупівля на −d, стоп −s від ціни докупівлі, тейк +100% від першого входу (а) або від середньої (б).
ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/l1d_run.py"""
import os, sys, pickle, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np
import st_lib as S, lstop6_run as L6

U = 750.0


def sim_d(r, d, s, tk):
    """→ (pnl $, час виходу, причина, чи була докупівля)."""
    e = r['e']; L = r['Ls']; H = r['Hs']; Pd = r['Pd']; n = r['n']; pa = e * (1 - d); avg = False; ja = -1; units = U / e; cost = S.COST * U; tp = 2 * e; sp = None
    for j in range(n):
        lo, hi = L[j], H[j]
        if not (lo > 0): continue
        fresh = False
        if not avg and lo <= pa:
            avg = True; ja = j; fresh = True; units += U / pa; cost += S.COST * U; sp = pa * (1 - s) if s else None
            if tk == 'b': tp = 2 * (2 * U / units)
        if avg and sp is not None and lo <= sp:
            fund = U * Pd[j] + U * (Pd[j] - Pd[ja]); return units * sp - 2 * U - cost - S.SLIP * 2 * U - fund, r['ti'] + j + 1, 'стоп', True
        if hi >= tp and not fresh:
            inv = (2 if avg else 1) * U; fund = U * Pd[j] + (U * (Pd[j] - Pd[ja]) if avg else 0); return units * tp - inv - cost - fund, r['ti'] + j + 1, 'тейк', avg
    j = n - 1; inv = (2 if avg else 1) * U; fund = U * Pd[j] + (U * (Pd[j] - Pd[ja]) if avg else 0)
    return units * r['cend'] - inv - cost - fund, r['ti'] + j + 1, 'час', avg


def rep(name, out, R):
    rows = [(r['t'], r['ci'], o[0], o[1], k) for k, (r, o) in enumerate(zip(R, out))]; a = L6.slots(rows); p1, p2, dd, n = L6.stat(a, S.T_L); kk = a[:, 3].astype(int); why = np.array([out[k][2] for k in kk]); av = np.array([out[k][3] for k in kk]); pn = a[:, 1]
    s = '%-30s угод %3d | %+7.0f / %+7.0f = %+7.0f$ | просадка $%5.0f | плюсових %2.0f%%, стопів %2.0f%%, тейків %2.0f%% | найгірша %+6.0f$' % (name, n, p1, p2, p1 + p2, dd, 100 * (pn > 0).mean(), 100 * (why == 'стоп').mean(), 100 * (why == 'тейк').mean(), pn.min())
    if av.any():
        q = pn[av]; w = why[av]; s += ' | з докупівлею %2.0f%%: тейк %2.0f%%, стоп %2.0f%%, за часом у мінус %2.0f%%, у сер. %+5.0f$' % (100 * av.mean(), 100 * (w == 'тейк').mean(), 100 * (w == 'стоп').mean(), 100 * ((w == 'час') & (q < 0)).mean(), q.mean())
    print(s); return p1, p2, dd


def main():
    R = pickle.load(open('/tmp/ws3/lstop6_rec.pkl', 'rb')); print('сигналів', len(R), '| навчання / останній рік = разом; 8 місць; 30 діб')
    base = [L6.sim(r, 0.34) + (False,) for r in R]; b1, b2, bd = rep('A  нинішній L1, $750', base, R)
    print('%-30s           | %+7.0f / %+7.0f = %+7.0f$ | просадка $%5.0f  (та сама найбільша сума на монету)' % ('A2 нинішній L1, $1,500', 2 * b1, 2 * b2, 2 * (b1 + b2), 2 * bd))
    # що буває після −55%
    for d in (0.35, 0.45, 0.55, 0.65):
        hit = back = dbl = mid = 0
        for r in R:
            e = r['e']; L = r['Ls'][:r['n']]; H = r['Hs'][:r['n']]; m = (L > 0) & (L <= e * (1 - d))
            if m.any():
                j = int(m.argmax()); hit += 1; h2 = H[j + 1:]; back += bool((h2 >= e).any()); dbl += bool((h2 >= 2 * e).any()); mid += bool((h2 >= 2 * (2 / (1 + 1 / (1 - d))) * e).any())
        print('  за 30 діб ціна сходила на −%d%% у %3d із %d сигналів (%.0f%%); з них потім: назад до ціни входу %d (%.0f%%), до +100%% від середньої %d (%.0f%%), до +100%% від входу %d (%.0f%%)' % (100 * d, hit, len(R), 100 * hit / len(R), back, 100 * back / max(hit, 1), mid, 100 * mid / max(hit, 1), dbl, 100 * dbl / max(hit, 1)))
    best = 0
    for tk, nm in (('a', 'тейк від входу'), ('b', 'тейк від середньої')):
        print('--', nm)
        for d in (0.35, 0.45, 0.55, 0.65):
            for s in (0.30, 0.50, 0):
                out = [sim_d(r, d, s, tk) for r in R]; p1, p2, dd = rep('%s докуп −%d%%, стоп %s' % ('►' if (d, s) == (0.55, 0.50) else ' ', 100 * d, ('−%d%%' % (100 * s)) if s else 'нема'), out, R); best += (p1 > 2 * b1) and (p2 > 2 * b2) and (dd <= 2 * bd)
    print('клітинок, кращих за A2 в обох періодах і з не більшою просадкою: %d із 24' % best)


if __name__ == '__main__':
    main()
