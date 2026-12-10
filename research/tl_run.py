"""TL (HYPOTHESES.md 10.12.2026): що далі, коли топ-трейдери сильно в шортах. Панель /tmp/panel.npz, /tmp/search_train.pkl."""
import math, os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
import search_run as S
from tt_run import TRADFI


def main():
    X, O, M, names = S.panel(); ci, tt, yy = M[:, 0], M[:, 1], M[:, 2]
    R, C, rules = pd.read_pickle('/tmp/search_train.pkl')
    crypto = ~np.isin(names[ci], list(TRADFI))
    tl = [k for k, c in enumerate(C) if c[0] == 'toppos' and c[1] == '<=']
    rid = {rules[i][0]: i for i in range(len(rules)) if len(rules[i]) == 1}
    te = np.flatnonzero((yy == 2) & crypto); mid = np.median(tt[te])
    for k in tl:
        c = C[k]; sub = R[R.rule == rid[k]]
        print('\n%s (навчання):' % S.cname(c))
        for side, xs in (('ШОРТ', range(8)), ('ЛОНГ', range(8, 16))):
            s2 = sub[sub.x.isin(list(xs))].sort_values('t', ascending=False)
            for _, r in s2.head(2).iterrows():
                print('   %s %-14s n=%d %+.2f%% (роки %+.2f / %+.2f), t %.1f' % (side, S.XN[int(r.x) % 8], r.n, r['mean'] * 100, r.y0 * 100, r.y1 * 100, r.t))
            ok = s2[(s2.y0 > 0) & (s2.y1 > 0)]
            if not len(ok):
                print('   %s: жоден вихід не в плюсі в обох роках' % side); continue
            b = ok.iloc[0]; x = int(b.x)
            m = S.cmask(X, c, te); idx = S.dedup(te[np.flatnonzero(m)], ci, tt, 72); v = O[idx, x].astype(float); g = np.isfinite(v); idx, v = idx[g], v[g]
            allv = O[te, x].astype(float); okb = np.isfinite(allv); B = pd.Series(allv[okb]).groupby(tt[te][okb]).mean()
            ex = v - B.reindex(tt[idx]).values
            wk = tt[idx] // 168; u, inv = np.unique(wk, return_inverse=True); ws = np.bincount(inv, weights=v); tw = ws.mean() / (ws.std(ddof=1) / math.sqrt(len(ws)))
            h1, h2 = v[tt[idx] < mid].mean() * 100, v[tt[idx] >= mid].mean() * 100
            passed = len(v) >= 100 and v.mean() * 100 >= 0.5 and tw >= 2 and h1 > 0 and h2 > 0 and np.nanmean(ex) > 0
            print('   → ПЕРЕВІРКА %s %s: угод %d, %+.2f%% на угоду, плюсових %.0f%%, t по тижнях %.1f, половини %+.2f / %+.2f, надлишок %+.2f в.п. → %s'
                  % (side, S.XN[x % 8], len(v), v.mean() * 100, (v > 0).mean() * 100, tw, h1, h2, np.nanmean(ex) * 100, 'ЗАРАХОВАНО' if passed else 'не зараховано'))


if __name__ == '__main__':
    main()
