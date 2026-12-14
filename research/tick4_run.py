"""TICK-4 (HYPOTHESES.md 15.12.2026): сплеск покупок після +50% за тиждень → шорт. Дані: /tmp/tick/min4/<SYM>.npz. ST_SUP=cg3 python3 research/tick4_run.py"""
import glob, os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S

D = '/tmp/tick/min4'; COST = .0015


def load(path):
    z = np.load(path); m = z['m']; days = z['days']; m0 = int(days.min()) * 1440; n = int(days.max() + 1) * 1440 - m0; i = m - m0
    have = np.zeros(n, bool)
    for d in days:
        have[int(d) * 1440 - m0:int(d + 1) * 1440 - m0] = True
    c = np.full(n, np.nan); o = np.full(n, np.nan); b = np.where(have, 0., np.nan); s = np.where(have, 0., np.nan); c[i] = z['c']; o[i] = z['o']; b[i] = z['buy']; s[i] = z['sell']
    c = np.where(have, pd.Series(c).ffill().values, np.nan); o = np.where(np.isfinite(o), o, np.where(have, np.r_[np.nan, c[:-1]], np.nan))
    return m0, o, c, b, s


if __name__ == '__main__':
    R = []; files = sorted(glob.glob(os.path.join(D, '*.npz'))); print('монет', len(files))
    for path in files:
        sym = os.path.basename(path)[:-4]; df = S.load_st(sym)
        if df is None:
            continue
        r168 = (df.c / df.c.shift(168) - 1); m0, o, c, b, s = load(path); n = len(c); v = b + s
        med = pd.Series(v).rolling(720, min_periods=360).median().shift(1).values; imb = (b - s) / np.maximum(v, 1e-9)
        for K in (5, 20):
            last = -10**9
            for i in np.flatnonzero((b >= K * med) & (med > 0) & (imb >= .3)):
                if i - last < 60 or i + 61 >= n or not np.isfinite(o[i + 1]) or not np.isfinite(c[i + 60]):
                    continue
                hr = (m0 + i) // 60 - 1
                if hr not in r168.index or not r168.loc[hr] >= .5:
                    continue
                last = i; e = o[i + 1]; path60 = c[i + 1:i + 61] / e - 1; adv = np.nanmax(path60)
                def stop(x):
                    j = np.flatnonzero(path60 >= x)
                    return -x - .003 - COST if len(j) else -(path60[-1]) - COST
                R.append((K, sym, (m0 + i) // 1440, -(c[i + 10] / e - 1) - COST, -path60[-1] - COST, -(c[i + 240] / e - 1) - COST if i + 240 < n and np.isfinite(c[i + 240]) else np.nan, adv, stop(.05), stop(.10)))
    A = pd.DataFrame(R, columns=['K', 's', 'day', 'r10', 'r60', 'r240', 'adv', 's5', 's10']); mid = int(A.day.median())
    for K in (5, 20):
        g = A[A.K == K]; d = g.groupby('day').r60.mean(); t = d.mean() / d.std() * np.sqrt(len(d)); top = g.s.value_counts().index[:5]; g5 = g[~g.s.isin(top)]
        print('K=%d: спрацювань %d на %d монетах, %d днів | шорт 60 хв %+.2f%% (медіана %+.2f%%, плюсових %.0f%%, t по днях %+.1f) | половини періоду %+.2f / %+.2f | без 5 найчастіших монет %+.2f%% (%d)' % (
            K, len(g), g.s.nunique(), g.day.nunique(), g.r60.mean() * 100, g.r60.median() * 100, (g.r60 > 0).mean() * 100, t, g[g.day < mid].r60.mean() * 100, g[g.day >= mid].r60.mean() * 100, g5.r60.mean() * 100, len(g5)))
        print('     10 хв %+.2f%% | 4 год %+.2f%% (%d) | проти шорта за годину: >= 5%% у %.1f%% випадків, >= 10%% у %.1f%%, найгірший %+.0f%% | зі стопом 5%%: %+.2f%%, зі стопом 10%%: %+.2f%% | найгірші 1%% угод у середньому %+.1f%%' % (
            g.r10.mean() * 100, g.r240.mean() * 100, g.r240.notna().sum(), (g.adv >= .05).mean() * 100, (g.adv >= .10).mean() * 100, g.adv.max() * 100, g.s5.mean() * 100, g.s10.mean() * 100, g.r60.nsmallest(max(1, len(g) // 100)).mean() * 100))
        q = pd.to_datetime(g.day * 86400, unit='s').dt.to_period('Q'); print('     за кварталами:', '; '.join('%s %+.2f%% (%d)' % (k, x.mean() * 100, len(x)) for k, x in g.r60.groupby(q)))
