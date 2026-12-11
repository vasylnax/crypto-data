"""DIL (HYPOTHESES.md 11.12.2026): розмивання (ріст кількості монет в обігу, CoinGecko CG3) як фільтр до L1 (0.40), CR, PS, LF, S1b. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/dil_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, cgx_run as G


def tdiff(r, t, a, b):
    u = np.zeros(len(r)); u[a] = -(r[a] - r[a].mean()) / a.sum(); u[b] = (r[b] - r[b].mean()) / b.sum(); U = pd.Series(u).groupby(t // 168).sum().values
    return (r[b].mean() - r[a].mean()) / max(np.sqrt((U ** 2).sum()), 1e-12)


if __name__ == '__main__':
    assert S.CG3
    SUP = S.supply_hist(); TR = G.trades(); hits = []; n = 0
    for lab, T in TR.items():
        T = T.reset_index(drop=True); d = (T.t.values // 24).astype(int); X = {k: np.full(len(T), np.nan) for k in (30, 90, 365)}
        for s, ix in T.groupby('s').indices.items():
            sup = SUP.get(s)
            if sup is None or not len(sup):
                continue
            sv = sup.reindex(range(int(sup.index.min()), int(sup.index.max()) + 1)).ffill(limit=5)
            for k in X:
                a = sv.reindex(d[ix] - 1).values; b = sv.reindex(d[ix] - 1 - k).values
                X[k][ix] = np.where((a > 0) & (b > 0), a / b - 1, np.nan)
        r = T.r.values; t = T.t.values; te = t >= S.T_L
        print('\n%s: %d угод (навчання %d, останній рік %d)' % (lab, len(T), (~te).sum(), te.sum()))
        for k in X:
            x = X[k]; ok = np.isfinite(x) & np.isfinite(r); pos = ok & (x > 0.001); n += 1
            if (pos & ~te).sum() < 60:
                print('  ріст за %3d діб: мало даних (зі значенням %d)' % (k, ok.sum())); continue
            q = np.quantile(x[pos & ~te], 0.8); a = ok & (x <= 0.001); b = ok & (x >= q); m = lambda mk: r[mk].mean() * 100
            if min((a & ~te).sum(), (b & ~te).sum(), (a & te).sum(), (b & te).sum()) < 30:
                print('  ріст за %3d діб: мало даних у групах (%d / %d, %d / %d); поріг сильного +%.1f%%' % (k, (a & ~te).sum(), (a & te).sum(), (b & ~te).sum(), (b & te).sum(), q * 100)); continue
            d1 = m(b & ~te) - m(a & ~te); d2 = m(b & te) - m(a & te); tt = tdiff(r, t, a, b); hit = d1 * d2 > 0 and abs(tt) >= 3
            mid = ok & (x > 0.001) & (x < q)
            print('  ріст за %3d діб: без розмивання %+6.2f / %+6.2f%% (n %d / %d) | помірне %+6.2f / %+6.2f%% | сильне (>= +%.1f%%) %+6.2f / %+6.2f%% (n %d / %d) | різниця %+.2f / %+.2f в.п., t %+.1f%s' % (
                k, m(a & ~te), m(a & te), (a & ~te).sum(), (a & te).sum(), m(mid & ~te), m(mid & te), q * 100, m(b & ~te), m(b & te), (b & ~te).sum(), (b & te).sum(), d1, d2, tt, '  ← ЗАРАХОВАНО' if hit else ''))
            if hit:
                hits.append((lab, k))
    print('\nПорівнянь %d. Зараховано: %s' % (n, hits or 'нічого'))
