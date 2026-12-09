"""Сигнали бота v2: що буде, якщо стоп і тейк стиснути за ціною (і взяти більше плече, щоб у відсотках від застави лишалось 8/12). Годинні свічки: коли стоп і тейк в одній свічці, рахую обидва порядки — песимістичний (спершу стоп) і оптимістичний (спершу тейк)."""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd, bth_lib as L, warnings; warnings.filterwarnings('ignore')
DIRS = ('/tmp/bth_y3', '/tmp/bth_y2', '/tmp/bth_local'); _C = {}


def hy(s, yi):
    if (s, yi) not in _C:
        _C[(s, yi)] = L.load('%s/%s.npz' % (DIRS[yi], s))
    return _C[(s, yi)]


def sim(H, i, delay, sl, tp, tp_first, cost):
    c, h, l, fr = H.c.values, H.h.values, H.l.values, H.fr.values; e = c[i] * 1.02; s0 = i + delay; pn = None; q = s0
    for q in range(s0 + 1, min(s0 + 73, len(c))):
        hs, ht = h[q] / e - 1 >= sl, l[q] / e - 1 <= -tp
        if hs and ht:
            pn = tp if tp_first else -sl; break
        if hs:
            pn = -sl; break
        if ht:
            pn = tp; break
    if pn is None:
        pn = 1 - c[q] / e
    return pn + fr[s0 + 1:q + 1].sum() - cost, q - s0


def main():
    T = pd.read_pickle('/tmp/trades3y.pkl'); V = T[(T.S1b == 1) & (T.oiusd < 11e6)]; rows = {}
    for r in V.itertuples():
        H = hy(r.sym, int(r.yi)); i = int(np.searchsorted(H.index.values, r.t))
        for sl, tp in ((0.08, 0.12), (0.04, 0.06), (0.02, 0.03), (0.016, 0.024), (0.01, 0.015)):
            for first in (False, True):
                for cost in (0.001, 0.0025):
                    rows.setdefault((sl, tp, first, cost), []).append(sim(H, i, int(r.delay), sl, tp, first, cost))
    base = np.array([x[0] for x in rows[(0.08, 0.12, False, 0.001)]]); print('угод %d; звірка з таблицею: %+.3f%% проти %+.3f%%' % (len(V), base.mean() * 100, V.p.mean() * 100))
    print('стоп/тейк за ціною | плече для 8/12 від застави | на угоду від розміру позиції: песимістично … оптимістично (комісія 0.1%) | те саме з витратами 0.25% | плюсових | годин в угоді')
    for sl, tp in ((0.08, 0.12), (0.04, 0.06), (0.02, 0.03), (0.016, 0.024), (0.01, 0.015)):
        a = np.array([x[0] for x in rows[(sl, tp, False, 0.001)]]); b = np.array([x[0] for x in rows[(sl, tp, True, 0.001)]]); a2 = np.array([x[0] for x in rows[(sl, tp, False, 0.0025)]]); b2 = np.array([x[0] for x in rows[(sl, tp, True, 0.0025)]])
        hrs = np.mean([x[1] for x in rows[(sl, tp, False, 0.001)]]); lev = 0.08 / sl
        print('  %4.1f%% / %4.1f%%   x%-4.1f   %+.2f%% … %+.2f%% (± %.2f)   |  %+.2f%% … %+.2f%%  | %2.0f–%2.0f%% | %.1f || від застави при цьому плечі: %+.1f%% … %+.1f%%' % (
            sl * 100, tp * 100, lev, a.mean() * 100, b.mean() * 100, a.std() / np.sqrt(len(a)) * 100, a2.mean() * 100, b2.mean() * 100, (a > 0).mean() * 100, (b > 0).mean() * 100, hrs, a2.mean() * 100 * lev, b2.mean() * 100 * lev))


if __name__ == '__main__':
    main()
