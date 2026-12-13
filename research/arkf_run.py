"""ARKF (HYPOTHESES.md 13.12.2026): потоки Arkham перед входом як фільтр нинішніх правил. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/arkf_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np
import cgx_run as G, wh_run as WH

if __name__ == '__main__':
    F = WH.flows(); A = {}
    for s, S in F.items():
        d = (S.index.values.astype('datetime64[D]').astype(np.int64)); inn = S.inn.values; out = S.out.values; A[s] = (d, np.r_[0, np.cumsum(inn)], np.r_[0, np.cumsum(out)])
    print('монет із потоками', len(A)); TR = G.trades()
    def feats(s, t):
        v = A.get(s) or A.get(s.replace('USDT', ''))
        if v is None:
            return (np.nan,) * 3
        d, ci, co = v; day = t // 24; i = np.searchsorted(d, day, 'left')
        if i < 30 or d[i - 1] < day - 2 or d[i - 30] < day - 40:
            return (np.nan,) * 3
        i7, o7 = ci[i] - ci[i - 7], co[i] - co[i - 7]; i30, o30 = ci[i] - ci[i - 30], co[i] - co[i - 30]
        return ((i7 - o7) / (i7 + o7) if i7 + o7 > 0 else np.nan, (i30 - o30) / (i30 + o30) if i30 + o30 > 0 else np.nan, (i7 + o7) / ((i30 + o30) * 7 / 30) if i30 + o30 > 0 else np.nan)
    for lab, T in TR.items():
        T = T.reset_index(drop=True); X = np.array([feats(s, int(t)) for s, t in zip(T.s.values, T.t.values)]); r = T.r.values; t = T.t.values
        for j, fn in enumerate(('net7', 'net30', 'acc')):
            f = X[:, j]; ok = np.isfinite(f)
            if ok.sum() < 150:
                print('%-4s %-5s мало угод із даними (%d із %d)' % (lab, fn, ok.sum(), len(T))); continue
            q1, q2 = np.quantile(f[ok], [1 / 3, 2 / 3]); lo = ok & (f <= q1); hi = ok & (f >= q2); mid = int(np.median(t[ok])); h2 = t >= mid; dd, tt = G.tdiff(r, t, lo, hi)
            d1 = r[hi & ~h2].mean() - r[lo & ~h2].mean(); d2 = r[hi & h2].mean() - r[lo & h2].mean(); enough = min((hi & ~h2).sum(), (lo & ~h2).sum(), (hi & h2).sum(), (lo & h2).sum()) >= 30
            print('%-4s %-5s угод із даними %4d із %4d; третини %+.2f / %+.2f | верхня %+.2f%%, нижня %+.2f%% | різниця за половинами %+.2f / %+.2f пп, t %+.1f%s' % (lab, fn, ok.sum(), len(T), q1, q2, r[hi].mean() * 100, r[lo].mean() * 100, d1 * 100, d2 * 100, tt, '  ← ЗАРАХОВАНО' if enough and d1 * d2 > 0 and abs(tt) >= 3 else ''))
