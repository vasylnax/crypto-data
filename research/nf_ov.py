"""NF-2, після перевірки (HYPOTHESES.md 12.12.2026): наскільки три зараховані правила перетинаються з CR, PS, LF і що лишається без перетину.
ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/nf_ov.py"""
import os, sys, pickle, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np
import st_lib as S, ws2_search as W, nf_build as NB

INF = np.inf

if __name__ == '__main__':
    assert S.CG3
    X, OL, OS, ci, t = W.load(); Z = np.load('/tmp/ws3/nf.npz'); O = {1: OL, -1: OS}; nn = lambda k, d: np.nan_to_num(X[k], nan=d)
    for f in NB.NFN:
        X[f] = Z[f]; S.FN[f] = NB.NFN[f]
    full = np.isfinite(OL).all(1) & np.isfinite(OS).all(1)
    REL = {'CR': (nn('crowd', -INF) >= 2.873) & (nn('loi', -INF) >= 7.1004), 'PS': (nn('dtop24', -INF) >= .2069) & (nn('snet24', INF) <= -.04195) & (nn('npump90', -INF) >= 3),
           'LF': (nn('loi', INF) <= 6.5383) & (nn('lcap', INF) <= 8.01) & (nn('fsum168', -INF) >= .287), 'L1': (nn('om', -INF) >= .4)}
    P = pickle.load(open('/tmp/ws3/nf.pkl', 'rb')); C = P['C']; TT = pickle.load(open('/tmp/ws3/nf_test.pkl', 'rb'))
    for r in TT:
        if not r['ok']:
            continue
        m = full.copy()
        for a in r['rule']:
            f, op, th = C[a]; x = X[f]; m &= (np.nan_to_num(x, nan=INF) <= th) if op == '<=' else (np.nan_to_num(x, nan=-INF) >= th)
        idx = S.dedup_rows(ci, t, np.flatnonzero(m), 168); side, e = r['side'], r['e']; v = O[side][idx, e].astype(float); tt = t[idx]; yr = np.where(tt < S.T_Y2, 0, np.where(tt < S.T_L, 1, 2))
        print('\n%s | %s | %s' % ('ЛОНГ' if side > 0 else 'ШОРТ', W.rname(r['rule'], C), S.exit_names(side)[e]))
        print('   за роками: ' + ' | '.join('%d-й: n %4d, %+6.2f%%, монет %3d' % (k + 1, (yr == k).sum(), v[yr == k].mean() * 100, len(set(ci[idx][yr == k]))) for k in range(3)))
        for nm, M in REL.items():
            ov = M[idx]
            if ov.mean() < .02:
                continue
            print('   перетин із %s: %2.0f%% угод | з перетином %+6.2f%% / %+6.2f%% | БЕЗ перетину: n %4d / %4d, %+6.2f%% / %+6.2f%% (t %.1f / %.1f)' % (
                nm, ov.mean() * 100, v[ov & (yr < 2)].mean() * 100 if (ov & (yr < 2)).any() else np.nan, v[ov & (yr == 2)].mean() * 100 if (ov & (yr == 2)).any() else np.nan, (~ov & (yr < 2)).sum(), (~ov & (yr == 2)).sum(),
                v[~ov & (yr < 2)].mean() * 100, v[~ov & (yr == 2)].mean() * 100, S.tweek(v[~ov & (yr < 2)], tt[~ov & (yr < 2)]), S.tweek(v[~ov & (yr == 2)], tt[~ov & (yr == 2)])))
