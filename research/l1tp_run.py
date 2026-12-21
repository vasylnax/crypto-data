"""L1TP (HYPOTHESES.md 21.12.2026): тейк L1 вище +100% і часткова фіксація. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/l1tp_run.py"""
import os, sys, pickle, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np
import st_lib as S, lstop6_run as L6

U = 750.0; ST = 0.34


def sim_t(r, T, part=0.0):
    """Тейк +T; part > 0 — на +100% закрити половину, решту вести до +part зі стопом на вході. → (pnl, час виходу, причина)."""
    e = r['e']; L = r['Ls']; H = r['Hs']; Pd = r['Pd']; n = r['n']; sp = e * (1 - ST); half = False; got = 0.0; q = 1.0
    for j in range(n):
        lo, hi = L[j], H[j]
        if not (lo > 0): continue
        if lo <= sp:
            if half: return got + q * U * (sp / e - 1) - q * U * (Pd[j]) - S.COST * U * q, r['ti'] + j + 1, 'половина+вхід'
            return U * (sp / e - 1) - S.COST * U - U * Pd[j] - S.SLIP * U, r['ti'] + j + 1, 'стоп'
        if part and not half and hi >= 2 * e:
            half = True; got = 0.5 * U * 1.0 - 0.5 * U * Pd[j] - S.COST * U * 0.5; q = 0.5; sp = e; continue
        tp = e * (1 + (part if half else T))
        if hi >= tp:
            if half: return got + q * U * (tp / e - 1) - q * U * Pd[j] - S.COST * U * q, r['ti'] + j + 1, 'тейк2'
            return U * (tp / e - 1) - S.COST * U - U * Pd[j], r['ti'] + j + 1, 'тейк'
    j = n - 1
    if half: return got + q * U * (r['cend'] / e - 1) - q * U * Pd[j] - S.COST * U * q, r['ti'] + j + 1, 'половина+час'
    return U * (r['cend'] / e - 1) - S.COST * U - U * Pd[j], r['ti'] + j + 1, 'час'


def rep(name, out, R, base=None):
    rows = [(r['t'], r['ci'], o[0], o[1], k) for k, (r, o) in enumerate(zip(R, out))]; a = L6.slots(rows); p1, p2, dd, n = L6.stat(a, S.T_L); kk = a[:, 3].astype(int); why = np.array([out[k][2] for k in kk]); pn = a[:, 1]
    y = [a[(a[:, 0] >= lo) & (a[:, 0] < hi), 1].sum() for lo, hi in ((0, S.T_Y2), (S.T_Y2, S.T_L), (S.T_L, 10 ** 9))]
    print('%-34s угод %3d | %+6.0f / %+6.0f = %+6.0f$ %s| роки %+5.0f / %+6.0f / %+6.0f | просадка $%4.0f | на угоду %+5.1f%% | плюсових %2.0f%%, стопів %2.0f%%, тейків %2.0f%%, за часом %2.0f%%' % (
        name, n, p1, p2, p1 + p2, ('(%+5.1f%%) ' % (100 * ((p1 + p2) / base - 1))) if base else '         ', y[0], y[1], y[2], dd, 100 * pn.mean() / U, 100 * (pn > 0).mean(), 100 * (why == 'стоп').mean(), 100 * np.isin(why, ['тейк', 'тейк2']).mean(), 100 * np.isin(why, ['час', 'половина+час']).mean()))
    return p1 + p2


def main():
    R = pickle.load(open('/tmp/ws3/lstop6_rec.pkl', 'rb')); print('сигналів', len(R), '| стоп 34%, 30 діб, 8 місць × $750 | навчання / останній рік = разом')
    b = rep('тейк 100% (як зараз)', [sim_t(r, 1.0) for r in R], R)
    for T in (1.2, 1.3, 1.4, 1.5, 1.75, 2.0, 2.5, 3.0): rep('тейк %d%%' % (100 * T), [sim_t(r, T) for r in R], R, b)
    rep('П1: половина на 100%, решта до 200%', [sim_t(r, 1.0, 2.0) for r in R], R, b); rep('П2: половина на 100%, решта до 300%', [sim_t(r, 1.0, 3.0) for r in R], R, b)
    # що після +100%
    hit = 0; lv = {1.2: 0, 1.5: 0, 2.0: 0, 3.0: 0}; back = 0; half_back = 0; left = []; mx = []
    for r in R:
        e = r['e']; L = r['Ls'][:r['n']]; H = r['Hs'][:r['n']]; ms = (L > 0) & (L <= e * (1 - ST)); mt = H >= 2 * e
        if not mt.any(): continue
        jt = int(mt.argmax())
        if ms.any() and int(ms.argmax()) <= jt: continue
        hit += 1; h2 = H[jt:]; l2 = L[jt + 1:]; left.append((r['n'] - jt) / 24); mx.append(h2.max() / e - 1)
        for k in lv: lv[k] += bool((h2 >= e * (1 + k)).any())
        back += bool(((l2 > 0) & (l2 <= e)).any()); half_back += bool(((l2 > 0) & (l2 <= 1.5 * e)).any())
    print('\nдійшли до +100%% раніше за стоп: %d із %d (%.0f%%); до кінця 30 діб у них лишалось у середньому %.0f діб' % (hit, len(R), 100 * hit / len(R), np.mean(left)))
    print('  з них далі за решту часу дійшли: до +120%% — %d (%.0f%%), +150%% — %d (%.0f%%), +200%% — %d (%.0f%%), +300%% — %d (%.0f%%); медіана найвищої точки +%.0f%%' % (lv[1.2], 100 * lv[1.2] / hit, lv[1.5], 100 * lv[1.5] / hit, lv[2.0], 100 * lv[2.0] / hit, lv[3.0], 100 * lv[3.0] / hit, 100 * np.median(mx)))
    print('  з них після +100%% опускались: до +50%% — %d (%.0f%%), до ціни входу — %d (%.0f%%)' % (half_back, 100 * half_back / hit, back, 100 * back / hit))


if __name__ == '__main__':
    main()
