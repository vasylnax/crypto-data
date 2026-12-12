"""ALLN (HYPOTHESES.md 12.12.2026): усі стратегії разом, з нинішніми місцями і без обмеження. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/alln_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import rob_run as RB

D = lambda y, m: int(pd.Timestamp(y, m, 1).timestamp() // 3600); P = [D(2023, 11), D(2024, 11), D(2025, 11), D(2027, 1)]


def one(C, use, sd):
    T, skip = RB.run(C, use, (), sd); T = T.copy(); T['usd'] = T.r.values * np.array([RB.CFG[k]['usd'] for k in T.k.values], float); T['mar'] = np.array([RB.CFG[k]['usd'] / RB.CFG[k]['lev'] for k in T.k.values], float)
    g = T.sort_values('tx'); eq = np.cumsum(g.usd.values); dd = (np.maximum.accumulate(np.r_[0, eq]) - np.r_[0, eq]).max(); m = pd.Series(g.usd.values, index=pd.to_datetime(g.tx.values * 3600, unit='s')).resample('ME').sum()
    ev = sorted([(t, 1, mr) for t, mr in zip(T.t.values, T.mar.values)] + [(t, -1, -mr) for t, mr in zip(T.tx.values, T.mar.values)]); c = mx = 0; mm = mxm = 0.0; tot = w = 0.0; last = ev[0][0]
    for t, d, mr in ev:
        tot += c * (t - last); w += t - last; last = t; c += d; mm += mr; mx = max(mx, c); mxm = max(mxm, mm)
    yr = [T[(T.t >= P[i]) & (T.t < P[i + 1])].usd.sum() for i in range(3)]; per = {k: (len(T[T.k == k]), T[T.k == k].usd.sum(), skip[k]['slots']) for k in use}
    return [len(T), *yr, dd, m.min(), mx, tot / w, mxm], per


if __name__ == '__main__':
    C = RB.cands(); RB.CFG['LF']['usd'] = 150; yrs = (P[3] - P[0]) / 8760 * (37.2 / 38)
    for lab, use, sl in (('А: наживо зараз (L1, v2, LF)', ['L1', 'v2', 'LF'], None), ('Б: плюс PS і CR', ['L1', 'v2', 'LF', 'PS', 'CR'], None), ('В: усі п\'ять без обмеження місць', ['L1', 'v2', 'LF', 'PS', 'CR'], 50), ('Г: L1, v2, LF без обмеження місць', ['L1', 'v2', 'LF'], 50)):
        old = {k: RB.CFG[k]['slots'] for k in RB.CFG}
        if sl:
            for k in RB.CFG:
                RB.CFG[k]['slots'] = sl
        rs = [one(C, use, sd) for sd in range(5)]; r = np.median(np.array([x[0] for x in rs], float), axis=0); per = rs[0][1]
        for k in RB.CFG:
            RB.CFG[k]['slots'] = old[k]
        print('%s\n   угод %d (%.0f на рік) | $ %+.0f / %+.0f / %+.0f, разом %+.0f | просадка $%.0f | найгірший місяць $%+.0f | одночасно до %d, у середньому %.1f | застава до $%.0f' % (lab, r[0], r[0] / 3.1, r[1], r[2], r[3], r[1:4].sum(), r[4], r[5], r[6], r[7], r[8]))
        print('   ' + ' | '.join('%s: %d угод, $%+.0f, пропущено через місця %d' % (k, *per[k]) for k in use))
