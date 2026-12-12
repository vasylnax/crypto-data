"""NET2 (HYPOTHESES.md 12.12.2026): L1 з місцями за мережею монети (стоп 34%, тейк 100%, 8 × $750). Сигнали — кеш lstop6_run.py.
ST_SUP=cg3 python3 research/net2_run.py"""
import os, sys, pickle, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np
import st_lib as S, lstop6_run as X, net_run as N

if __name__ == '__main__':
    REC = pickle.load(open('/tmp/ws3/lstop6_rec.pkl', 'rb')); G = N.coin_groups(); T = np.array([r['t'] for r in REC]); split = int(np.median(T)); ci = np.array([r['ci'] for r in REC]); g = {k: v[ci] for k, v in G.items()}
    pn = np.array([X.sim(r, .34)[0] for r in REC]); why = np.array([X.sim(r, .34)[2] for r in REC])
    print('сигналів %d на %d монетах; мережа відома для %.0f%% сигналів' % (len(REC), len(set(ci)), np.isfinite(g['own']).mean() * 100))
    print('без місць, на сигнал: ' + ' | '.join('%s: n %d (монет %d), $%+.0f, стопів %.0f%%, тейків %.0f%%' % (nm, m.sum(), len(set(ci[m])), pn[m].mean(), (why[m] == 'стоп').mean() * 100, (why[m] == 'тейк').mean() * 100) for nm, m in (
        ('одна мережа', g['multi'] == 0), ('кілька мереж', g['multi'] == 1), ('BNB Chain', g['bsc'] == 1), ('Ethereum', g['eth'] == 1), ('Solana', g['sol'] == 1), ('мережа невідома', ~np.isfinite(g['own'])))))
    ref = None
    for lab, keep in (('усі сигнали', np.ones(len(REC), bool)), ('без монет на кількох мережах', ~(g['multi'] == 1)), ('лише BNB Chain', g['bsc'] == 1), ('без Ethereum', ~(g['eth'] == 1)), ('лише одна мережа або BNB Chain', (g['multi'] == 0) | (g['bsc'] == 1))):
        a = X.slots([(r['t'], r['ci'], *X.sim(r, .34)[:2], k) for k, r in enumerate(REC) if keep[k]]); s = X.stat(a, split); y = np.where(a[:, 0] < S.T_Y2, 0, np.where(a[:, 0] < S.T_L, 1, 2))
        if ref is None:
            ref = s; mark = '  (зараз)'
        else:
            mark = '  ← більше в обох половинах' if s[0] > ref[0] and s[1] > ref[1] else ''
        print('%-32s сигналів %3d → угод %3d | $ %+6.0f / %+6.0f | просадка $%4.0f | за роками %+5.0f / %+6.0f / %+6.0f | на угоду $%+4.0f%s' % (lab, keep.sum(), s[3], s[0], s[1], s[2], *[a[y == k, 1].sum() for k in range(3)], a[:, 1].mean(), mark))
