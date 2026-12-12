"""NET2, додаток (питання користувача 12.12.2026 15:20 «може мережу Ethereum прибрати?»): розклад тих самих узятих угод L1 (усі сигнали, 8 місць, стоп 34%) за мережею монети і скільки сигналів пропущено через зайняті місця. Нічого не відбирає.
ST_SUP=cg3 python3 research/net2b_run.py"""
import os, sys, pickle, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np
import lstop6_run as X, net_run as N

if __name__ == '__main__':
    REC = pickle.load(open('/tmp/ws3/lstop6_rec.pkl', 'rb')); G = N.coin_groups(); T = np.array([r['t'] for r in REC]); split = int(np.median(T)); ci = np.array([r['ci'] for r in REC]); g = {k: v[ci] for k, v in G.items()}
    sm = [X.sim(r, .34) for r in REC]; why = np.array([x[2] for x in sm]); rows = [(r['t'], r['ci'], *sm[k][:2], k) for k, r in enumerate(REC)]; a = X.slots(rows); k = a[:, 3].astype(int); h2 = a[:, 0] >= split
    for lab, m in (('усі', np.ones(len(k), bool)), ('Ethereum', g['eth'][k] == 1), ('BNB Chain', g['bsc'][k] == 1), ('інша відома', (g['eth'][k] == 0) & (g['bsc'][k] == 0)), ('невідома', ~np.isfinite(g['own'][k])), ('одна мережа', g['multi'][k] == 0), ('кілька мереж', g['multi'][k] == 1)):
        print('%-13s угод %3d (%3d / %3d) | $ %+6.0f / %+6.0f | на угоду $%+4.0f / $%+4.0f | стопів %2.0f%% / %2.0f%% | тейків %2.0f%% / %2.0f%%' % (lab, m.sum(), (m & ~h2).sum(), (m & h2).sum(), a[m & ~h2, 1].sum(), a[m & h2, 1].sum(), a[m & ~h2, 1].mean() if (m & ~h2).any() else 0, a[m & h2, 1].mean() if (m & h2).any() else 0,
            *[(why[k[m & hh]] == w).mean() * 100 if (m & hh).any() else 0 for w in ('стоп', 'тейк') for hh in (~h2, h2)]))
    op = []; full = same = 0
    for t, c, pnl, e, kk in sorted(rows):
        op = [(ee, cc) for ee, cc in op if ee > t]
        if any(cc == c for ee, cc in op):
            same += 1; continue
        if len(op) >= 8:
            full += 1; continue
        op.append((e, c))
    print('сигналів %d: узято %d, пропущено бо монета вже відкрита %d, бо всі 8 місць зайняті %d' % (len(rows), len(a), same, full))
    e = g['eth'][k] == 1; b = np.array([a[e & (np.arange(len(k)) % 2 == j), 1].sum() for j in (0, 1)]); print('Ethereum: монет з угодами %d; найкращі 5 угод дали $%+.0f із $%+.0f' % (len(set(ci[k[e]])), np.sort(a[e, 1])[-5:].sum(), a[e, 1].sum()))
