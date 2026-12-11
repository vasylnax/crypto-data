"""AUD-1/2, крок із місцями (HYPOTHESES.md 11.12.2026): підтверджені ознаки як фільтр у робота ROB — CR (4 × $300) і v2 (8 × $1,000), кожне окремо.
ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/aud1b_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np
import st_lib as S, ws2_search as W, rob_run as RB

if __name__ == '__main__':
    assert S.CG3
    X, OL, OS, ci, t = W.load(); del OL, OS; names = np.array(S.all_names()); cm = {n: i for i, n in enumerate(names)}
    a_ = np.searchsorted(ci, np.arange(len(names)), 'left'); b_ = np.searchsorted(ci, np.arange(len(names)), 'right')

    def row(c, tt):
        a, b = a_[c], b_[c]
        if a == b:
            return -1
        j = np.searchsorted(t[a:b], tt, 'right') - 1
        return a + j if j >= 0 and tt - t[a + j] <= 6 else -1

    C = RB.cands(); C = C[C.k.isin(['CR', 'v2'])].reset_index(drop=True); rw = np.array([row(cm[s], int(x)) if s in cm else -1 for s, x in zip(C.s.values, C.t.values)])
    for f in ('crowd', 'maxpump90', 'om', 'lcap', 'vol168', 'toppos'):
        C[f] = np.where(rw >= 0, X[f][np.maximum(rw, 0)], np.nan)

    def show(lab, D, k):
        res = []
        for sd in range(5):
            T, _ = RB.run(D, [k], (), sd); u = RB.CFG[k]['usd']; te = T.t.values >= S.T_L; eq = np.cumsum(T.sort_values('tx').r.values * u); dd = (np.maximum.accumulate(eq) - eq).max() if len(eq) else 0
            res.append(((~te).sum(), te.sum(), T.r[~te].mean() * 100, T.r[te].mean() * 100, T.r[~te].sum() * u, T.r[te].sum() * u, dd, (T.r <= -.9 * (0.5 if k == 'CR' else 0.08)).mean() * 100))
        m = np.median(np.array(res), 0); print('   %-46s угод %4.0f / %4.0f | на угоду %+6.2f / %+6.2f%% | $ %+7.0f / %+7.0f | просадка $%5.0f | стопів %2.0f%%' % (lab, *m)); return m

    for k, title, variants in (
        ('CR', 'CR шорт, 4 місця × $300 (кандидатів-годин %d)', [('як зараз', None), ('без нижньої третини натовпу (>= 3.05)', C.crowd >= 3.05), ('без нижньої третини «найбільший ріст 90 д» (>= 0.281)', C.maxpump90 >= .281),
                                                                 ('без нижньої третини OI/кап (>= 0.0173)', C.om >= .0173), ('без верхньої третини капіталізації (<= $2.7 млрд)', C.lcap <= 9.43), ('без нижньої третини волатильності (>= 0.0095)', C.vol168 >= .00954),
                                                                 ('розвідка: лише верхня третина натовпу (>= 3.62)', C.crowd >= 3.62), ('розвідка: лише верхня третина «найбільший ріст» (>= 0.448)', C.maxpump90 >= .448),
                                                                 ('розвідка: ріст >= 0.281 і натовп >= 3.05', (C.maxpump90 >= .281) & (C.crowd >= 3.05))]),
        ('v2', 'v2 шорт, 8 місць × $1,000 (кандидатів %d)', [('як зараз', None), ('без верхньої третини OI/кап (< 0.0777)', ~(C.om >= .0777)), ('без нижньої третини капіталізації (>= $63 млн)', ~(C.lcap < 7.8)),
                                                             ('розвідка: без OI/кап >= 0.20', ~(C.om >= .20)), ('розвідка: без OI/кап >= 0.40 (зона L1)', ~(C.om >= .40)), ('розвідка: лише капіталізація >= $79 млн', C.lcap >= 7.9),
                                                             ('розвідка: без (OI/кап >= 0.20 і кап < $79 млн)', ~((C.om >= .20) & (C.lcap < 7.9)))])):
        D = C[C.k == k]; print('\n' + title % len(D)); base = None
        for lab, m in variants:
            r = show(lab, D if m is None else D[m.loc[D.index].values], k)
            if base is None:
                base = r
            elif not lab.startswith('розвідка'):
                print('      → %s' % ('КАНДИДАТ: $ більше в обох періодах' if r[4] > base[4] and r[5] > base[5] else 'не кандидат ($ не більше в обох періодах)'))
