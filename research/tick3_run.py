"""TICK-3 (HYPOTHESES.md 15.12.2026): сплеск покупок + стан монети. ST_SUP=cg3 python3 research/tick3_run.py"""
import json, os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, tick2_run as T2

COND = ('C1 OI/кап >= 0.40', 'C2 за 7 діб >= +50%', 'C3 фандинг <= −0.05%', 'C4 рахунки л/ш <= 0.8', 'C5 OI за добу >= +15%', 'C6 >= +86.5% над дном 90 діб', 'C7 спокійна доба')


def state(sym, SUP):
    df = S.load_st(sym); c, h, l, oi = df.c, df.h, df.l, df.oi; day = df.index.values // 24; su = SUP.get(sym)
    om = oi.values / su.reindex(np.arange(day.min(), day.max() + 1)).ffill(limit=3).reindex(day).values if su is not None and len(su) else np.full(len(df), np.nan)
    F = pd.DataFrame({'C1': om >= .40, 'C2': (c / c.shift(168) - 1 >= .5).values, 'C3': (df.flast <= -.0005).values, 'C4': (df.crowd <= .8).values, 'C5': (oi / oi.shift(24) - 1 >= .15).values,
                      'C6': (c / l.rolling(2160, min_periods=1500).min() - 1 >= .865).values, 'C7': (h.rolling(24, min_periods=18).max() / l.rolling(24, min_periods=18).min() - 1 <= .12).values}, index=df.index)
    return F


if __name__ == '__main__':
    plan = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tick2_plan.json'))); syms = [s for s in plan['syms'] if os.path.exists(os.path.join(T2.D, s + '.npz'))]; SUP = S.supply_hist(); R = []
    for k, sym in enumerate(syms):
        m0, o, c, b, s = T2.load(sym); n = len(c); v = b + s; med = pd.Series(v).rolling(720, min_periods=360).median().shift(1).values; imb = (b - s) / np.maximum(v, 1e-9); F = state(sym, SUP)
        for K in (5, 20):
            last = -10**9
            for i in np.flatnonzero((b >= K * med) & (med > 0) & (imb >= .3)):
                if i - last < 60 or i + 1 >= n or not np.isfinite(o[i + 1]):
                    continue
                last = i; e = o[i + 1]; hr = (m0 + i) // 60 - 1
                if hr not in F.index:
                    continue
                R.append((K, k < len(syms) // 2, (m0 + i) // 1440, c[i + 60] / e - 1 - T2.COST if i + 60 < n else np.nan, c[i + 240] / e - 1 - T2.COST if i + 240 < n else np.nan, *F.loc[hr].values))
    A = pd.DataFrame(R, columns=['K', 'a', 'day', 'r60', 'r240', 'C1', 'C2', 'C3', 'C4', 'C5', 'C6', 'C7']).dropna(subset=['r60'])
    for K in (5, 20):
        for j, lab in enumerate(COND):
            g = A[(A.K == K) & (A['C%d' % (j + 1)] == True)]  # noqa: E712
            if len(g) < 5:
                print('K=%-2d %-30s спрацювань %d' % (K, lab, len(g))); continue
            d = g.groupby('day').r60.mean(); t = d.mean() / d.std() * np.sqrt(len(d)) if len(d) > 2 and d.std() > 0 else 0; h1, h2 = g[g.a].r60.mean() * 100, g[~g.a].r60.mean() * 100
            ok = len(g) >= 100 and g.r60.mean() >= .003 and t >= 3 and h1 > 0 and h2 > 0; sh = len(g) >= 100 and g.r60.mean() <= -.006 and t <= -3
            print('K=%-2d %-30s спрацювань %5d (монет %2d) | 60 хв %+.2f%% (медіана %+.2f%%, t %+.1f; половини %+.2f / %+.2f) | 4 год %+.2f%%%s' % (K, lab, len(g), g.groupby(['a', 'day']).ngroups and len(set(zip(g.a, g.day))) and 0 or 0, g.r60.mean() * 100, g.r60.median() * 100, t, h1, h2, g.r240.mean() * 100, '  ← КАНДИДАТ лонг' if ok else ('  ← кандидат шорт' if sh else '')))
