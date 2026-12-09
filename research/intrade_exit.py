"""Чи дає щось ранній вихід з угоди бота v2: вартість «тримати далі» в контрольних точках. Рахує на годинних даних тим самим рушієм, що й таблиця угод."""
import sys, os, pickle; sys.path.insert(0, 'research')
import numpy as np, pandas as pd, replay_sets as RS, warnings; warnings.filterwarnings('ignore')
T = pd.read_pickle('/tmp/trades3y.pkl'); V = T[(T.S1b == 1) & (T.oiusd < 11e6)].copy(); T0 = 495240
DIRS = ('/tmp/bth_y3', '/tmp/bth_y2', '/tmp/bth_local'); import bth_lib as L; _C = {}
def hy(sym, yi):
    k = (sym, yi)
    if k not in _C: _C[k] = L.load('%s/%s.npz' % (DIRS[yi], sym))
    return _C[k]
rows = []; bad = 0
for r in V.itertuples():
    H = hy(r.sym, int(r.yi)); ix = H.index.values; i = int(np.searchsorted(ix, r.t))
    if i >= len(ix) or ix[i] != r.t: bad += 1; continue
    c = H.c.values; o = H.o.values; h = H.h.values; l = H.l.values; fr = H.fr.values; e = c[i] * 1.02; s0 = i + int(r.delay); j = s0 + int(r.hold)
    # звірка з таблицею: перерахунок результату
    pn = None
    for q in range(s0 + 1, s0 + 73):
        if h[q] / e - 1 >= 0.08: pn = -0.08; break
        if l[q] / e - 1 <= -0.12: pn = 0.12; break
    if pn is None: pn = 1 - c[q] / e
    pf = pn + fr[s0 + 1:q + 1].sum() - 0.001
    if abs(pf - r.p) > 1e-6 or q != j: bad += 1; continue
    for k in (3, 6, 12, 24, 48):
        if r.hold > k and s0 + k + 1 < len(c):
            u = 1 - c[s0 + k] / e                                       # нереалізований результат шорта на закритті години k
            px = 1 - o[s0 + k + 1] / e + fr[s0 + 1:s0 + k + 1].sum() - 0.001   # вихід на відкритті наступної години
            seg = slice(s0 + 1, s0 + k + 1)
            rows.append({'sym': r.sym, 't': int(r.t), 'new': r.t >= T0, 'yi': int(r.yi), 'k': k, 'u': u, 'px': px, 'p': r.p, 'cv': r.p - px, 'fpaid': fr[seg].sum(),
                         'mae': 1 - h[seg].max() / e, 'mfe': 1 - l[seg].min() / e, 'f': r.f, 'fint': r.fint,
                         'oi_ch': (H.oi.values[s0 + k] * c[s0 + k]) / max(H.oi.values[s0] * c[s0], 1e-9) - 1, 'crowd_ch': H.crowd.values[s0 + k] - H.crowd.values[s0]})
X = pd.DataFrame(rows); X.to_pickle('/tmp/intrade.pkl'); print('угод', len(V), 'не зійшлось', bad, 'точок', len(X))
se = lambda x: x.std() / np.sqrt(len(x)) if len(x) > 1 else np.nan
def line(nm, Q): return '  %-30s n=%4d | закрити зараз %+.2f%% | тримати далі %+.2f%% | тримати краще на %+.2f в.п. ± %.2f' % (nm, len(Q), Q.px.mean() * 100, Q.p.mean() * 100, Q.cv.mean() * 100, se(Q.cv) * 100)
for lab, Z in (('ДО 01.07.2026', X[~X.new]), ('ПІСЛЯ 01.07.2026', X[X.new])):
    print('\n' + lab)
    for k in (3, 6, 12, 24, 48):
        Q = Z[Z.k == k]; print(' через %d год після входу:' % k); print(line('усі відкриті', Q))
        for lo, hi, nm in ((-1, -0.04, 'у мінусі глибше 4%'), (-0.04, 0, 'у мінусі до 4%'), (0, 0.04, 'у плюсі до 4%'), (0.04, 1, 'у плюсі понад 4%')):
            S = Q[(Q.u > lo) & (Q.u <= hi)]
            if len(S) >= 8: print(line(nm, S))
