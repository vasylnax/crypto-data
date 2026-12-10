"""TRAP (HYPOTHESES.md 10.12.2026): фільтр «застряглі лонги» для лонгу OML. Потрібен /tmp/omf_events.pkl (research/omf_run.py) і /tmp/bth_*."""
import math, os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
import bth_lib as L
from search_run import DIRS
from oml_run import tweek


def feats(s, yi):
    df = L.load('%s/%s.npz' % (DIRS[yi][0], s)); ix = pd.RangeIndex(int(df.index.min()), int(df.index.max()) + 1); df = df.reindex(ix)
    c, h = df.c, df.h; r72 = c / c.shift(72) - 1
    up = ((r72 >= 0.5) & (r72.shift(1) < 0.5)).astype(float)
    F = pd.DataFrame(index=ix)
    F['dhi30'] = c / h.rolling(720, min_periods=600).max() - 1
    F['dhi90'] = c / h.rolling(2160, min_periods=1500).max() - 1
    F['maxpump90'] = r72.shift(168).rolling(1992, min_periods=1300).max()
    F['npump90'] = up.shift(168).rolling(1992, min_periods=1300).sum()
    return F


def main():
    D = pd.read_pickle('/tmp/omf_events.pkl'); cache = {}; vals = []
    for r in D.itertuples():
        k = (r.s, r.yi)
        if k not in cache:
            cache[k] = feats(*k)
        F = cache[k]; vals.append(F.loc[r.t].to_dict() if r.t in F.index else {})
    D = pd.concat([D.reset_index(drop=True), pd.DataFrame(vals)], axis=1)
    D['clean'] = (D.npump90 == 0).astype(float).where(D.npump90.notna())
    tr, te = D[D.yi < 2], D[D.yi == 2]; base_tr, base_te = tr.r.mean() * 100, te.r.mean() * 100
    print('ознаки є: навчання %d з %d, останній рік %d з %d' % (tr.dhi90.notna().sum(), len(tr), te.dhi90.notna().sum(), len(te)))
    C = []
    for f in ('dhi30', 'dhi90', 'maxpump90', 'npump90'):
        x = tr[f].dropna()
        for q in sorted(set(np.round(x.quantile([0.2, 0.33, 0.67, 0.8]).values, 4))):
            C += [(f, '<=', float(q)), (f, '>=', float(q))]
    C += [('clean', '>=', 1.0), ('clean', '<=', 0.0)]
    NM = {'dhi30': 'від максимуму 30 днів', 'dhi90': 'від максимуму 90 днів', 'maxpump90': 'найбільший ріст за 72 год у попередні 90 днів', 'npump90': 'ростів >= +50% за 90 днів', 'clean': 'ще не стріляла (1 = так)'}
    res = []
    hv = tr[tr.dhi90.notna()]; nv = tr[tr.dhi90.isna()]; hv2 = te[te.dhi90.notna()]; nv2 = te[te.dhi90.isna()]
    print('описово — історії < 90 днів (молоді монети або початок файлу): навчання %d подій %+.2f%% проти %d з історією %+.2f%%; останній рік %d подій %+.2f%% проти %d %+.2f%%'
          % (len(nv), nv.r.mean() * 100, len(hv), hv.r.mean() * 100, len(nv2), nv2.r.mean() * 100, len(hv2), hv2.r.mean() * 100))
    tr = tr[tr.dhi90.notna()]; te = te[te.dhi90.notna()]; base_tr, base_te = tr.r.mean() * 100, te.r.mean() * 100    # порівнюю лише події, де ознаки є
    for c in C:
        m = (tr[c[0]] <= c[2]) if c[1] == '<=' else (tr[c[0]] >= c[2])
        a, b = tr.r[m], tr.r[~m & tr[c[0]].notna()]
        if len(a) < 150 or len(b) < 30:
            continue
        se = math.sqrt(a.var() / len(a) + b.var() / len(b)); td = (a.mean() - b.mean()) / se
        res.append((td, c, len(a), a.mean() * 100, (a > 0).mean() * 100, b.mean() * 100, set(tr.index[m])))
    res.sort(key=lambda r: -r[0])
    print('\nНАВЧАННЯ (база %+.2f%%):' % base_tr)
    for td, c, n, am, aw, bm, _ in res:
        print('   %-48s %s %-8.3g залишено %3d: %+6.2f%% (плюсових %.0f%%) проти %+6.2f%%, t %+.1f' % (NM[c[0]], '≤' if c[1] == '<=' else '≥', c[2], n, am, aw, bm, td))
    sel = []
    for td, c, n, am, aw, bm, st in res:
        if td >= 2.5 and am >= base_tr + 3 and not any(len(st & s2) > 0.6 * min(len(st), len(s2)) for *_, s2 in sel):
            sel.append((td, c, n, am, aw, bm, st))
        if len(sel) == 3:
            break
    print('\nвідібрано: %d. ПЕРЕВІРКА (останній рік, база %+.2f%%):' % (len(sel), base_te))
    mid = te.t.median()
    for td, c, *_ in sel:
        m = (te[c[0]] <= c[2]) if c[1] == '<=' else (te[c[0]] >= c[2]); x = te[m]
        tw = tweek(x.r.values, x.t.values); h1, h2 = x.r[x.t < mid].mean() * 100, x.r[x.t >= mid].mean() * 100
        ok = len(x) >= 100 and x.r.mean() * 100 >= 4 and x.r.mean() * 100 >= base_te + 2 and tw >= 2 and h1 > 0 and h2 > 0
        m = m & te[c[0]].notna()
        print('   %s %s %.3g: угод %d, %+.2f%% (плюсових %.0f%%), t по тижнях %.1f, половини %+.2f / %+.2f; відкинуті %+.2f%% → %s'
              % (NM[c[0]], '≤' if c[1] == '<=' else '≥', c[2], len(x), x.r.mean() * 100, (x.r > 0).mean() * 100, tw, h1, h2, te.r[~m].mean() * 100, 'ЗАРАХОВАНО' if ok else 'не зараховано'))


if __name__ == '__main__':
    main()
