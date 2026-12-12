"""L1N (HYPOTHESES.md 12.12.2026): кількість місць і розмір угоди L1 (кеш lstop6, стоп 34%, тейк 100%). ST_SUP=cg3 python3 research/l1n_run.py"""
import os, sys, pickle, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import lstop6_run as X

if __name__ == '__main__':
    REC = pickle.load(open('/tmp/ws3/lstop6_rec.pkl', 'rb')); T = np.array([r['t'] for r in REC]); split = int(np.median(T)); sm = [X.sim(r, .34) for r in REC]; rows = sorted((r['t'], r['ci'], *sm[k][:2], k) for k, r in enumerate(REC))
    for N, usd in ((8, 750), (10, 750), (12, 750), (12, 500), (16, 375)):
        op = []; tk = []; full = 0
        for t, ci, pnl, e, k in rows:
            op = [(ee, cc) for ee, cc in op if ee > t]
            if any(cc == ci for ee, cc in op):
                continue
            if len(op) >= N:
                full += 1; continue
            op.append((e, ci)); tk.append((t, pnl * usd / 750, e))
        a = np.array(tk); o = np.argsort(a[:, 2]); eq = np.cumsum(a[o, 1]); dd = (np.maximum.accumulate(np.r_[0, eq]) - np.r_[0, eq]).max(); m = pd.Series(a[:, 1], index=pd.to_datetime(a[:, 2] * 3600, unit='s')).resample('ME').sum()
        yrs = (T.max() - T.min()) / 8760
        print('%2d × $%3d: угод %3d (%.0f на рік) | $ %+6.0f / %+6.0f | просадка $%4.0f | найгірший місяць $%+5.0f | пропущено через місця %2d | застава до $%4.0f' % (N, usd, len(a), len(a) / yrs, a[a[:, 0] < split, 1].sum(), a[a[:, 0] >= split, 1].sum(), dd, m.min(), full, N * usd / 2))
