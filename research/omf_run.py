"""OMF (HYPOTHESES.md 10.12.2026): фільтр для лонгу OML (OI/кап >= 0.2, стоп 50%, без тейка, 14 діб).
Потрібні /tmp/oml_ev.pkl (research/oml_run.py) і /tmp/panel.npz (research/search_run.py build). Запуск: python3 research/omf_run.py"""
import math, os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
import search_run as S
from oml_run import EX, tweek

J = EX.index((0.5, 10.0, 336))


def main():
    E = pd.read_pickle('/tmp/oml_ev.pkl')[0.2]
    X, O, M, names = S.panel()
    key = {(str(names[c]), int(y), int(t)): i for i, (c, t, y) in enumerate(M)}
    rows = []
    for s, yi, t, v, om in E:
        i = key.get((s, yi, t))
        if i is None or not np.isfinite(v[J]):
            continue
        rows.append(dict(s=s, yi=yi, t=t, r=v[J], om=om, **{k: float(X[k][i]) for k in S.FEAT}))
    D = pd.DataFrame(rows); tr = D[D.yi < 2]; te = D[D.yi == 2]
    print('подій із ознаками: навчання %d (база %+.2f%%, плюсових %.0f%%), останній рік %d (база %+.2f%%)' % (len(tr), tr.r.mean() * 100, (tr.r > 0).mean() * 100, len(te), te.r.mean() * 100))
    F = S.FEAT + ['om']; C = []
    for f in F:
        x = tr[f].dropna()
        if len(x) < 100 or x.nunique() < 5:
            continue
        for p, q in zip((20, 33, 67, 80), x.quantile([0.2, 0.33, 0.67, 0.8])):
            C.append((f, '<=' if p < 50 else '>=', float(q)))
    res = []
    for c in C:
        m = (tr[c[0]] <= c[2]) if c[1] == '<=' else (tr[c[0]] >= c[2])
        a, b = tr.r[m], tr.r[~m]
        if len(a) < 150 or len(b) < 30:
            continue
        se = math.sqrt(a.var() / len(a) + b.var() / len(b)); td = (a.mean() - b.mean()) / se if se > 0 else 0
        res.append((td, c, a.mean() * 100, (a > 0).mean() * 100, len(a), b.mean() * 100, set(tr.index[m])))
    res.sort(key=lambda r: -r[0])
    print('\nНАВЧАННЯ — найсильніші ознаки (залишені проти відкинутих):')
    for td, c, am, aw, n, bm, _ in res[:12]:
        print('   %-45s залишено %4d: %+6.2f%% (плюсових %.0f%%) проти %+6.2f%%, t %.1f' % (S.cname(c) if c[0] != 'om' else 'OI/кап %s %.2f' % ('≤' if c[1] == '<=' else '≥', c[2]), n, am, aw, bm, td))
    print('   ...найслабші (фільтр навпаки):')
    for td, c, am, aw, n, bm, _ in res[-5:]:
        print('   %-45s залишено %4d: %+6.2f%% проти %+6.2f%%, t %.1f' % (S.cname(c) if c[0] != 'om' else 'OI/кап', n, am, bm, td))
    base_tr = tr.r.mean() * 100; sel = []
    for td, c, am, aw, n, bm, st in res:
        if td < 2.5 or am < base_tr + 3:
            continue
        if any(len(st & s2) > 0.6 * min(len(st), len(s2)) for *_, s2 in sel):
            continue
        sel.append((td, c, am, aw, n, bm, st))
        if len(sel) == 5:
            break
    print('\nвідібрано фільтрів: %d' % len(sel))
    base_te = te.r.mean() * 100; mid = te.t.median()
    print('ПЕРЕВІРКА (останній рік, один раз): база %+.2f%% на угоду, %d угод' % (base_te, len(te)))
    for td, c, am, aw, n, bm, _ in sel:
        m = (te[c[0]] <= c[2]) if c[1] == '<=' else (te[c[0]] >= c[2]); x = te[m]
        if len(x) < 3:
            print('   %s: угод %d' % (S.cname(c), len(x))); continue
        tw = tweek(x.r.values, x.t.values); h1, h2 = x.r[x.t < mid].mean() * 100, x.r[x.t >= mid].mean() * 100
        ok = len(x) >= 100 and x.r.mean() * 100 >= 4 and x.r.mean() * 100 >= base_te + 2 and tw >= 2 and h1 > 0 and h2 > 0
        nm = S.cname(c) if c[0] != 'om' else 'OI/кап %s %.2f' % ('≤' if c[1] == '<=' else '≥', c[2])
        print('   %-45s угод %4d: %+.2f%% на угоду (плюсових %.0f%%), t по тижнях %.1f, половини %+.2f / %+.2f; решта %+.2f%% → %s'
              % (nm, len(x), x.r.mean() * 100, (x.r > 0).mean() * 100, tw, h1, h2, te.r[~m].mean() * 100, 'ЗАРАХОВАНО' if ok else 'не зараховано'))
    D.to_pickle('/tmp/omf_events.pkl')


if __name__ == '__main__':
    main()
