"""SOCQ (HYPOTHESES.md 11.12.2026): соцактивність перед входом як фільтр п'яти правил. Дані: bt-lchx → /tmp/lchx. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/socq_run.py"""
import os, sys, glob, gzip, json, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np
import st_lib as S, cgx_run as G

if __name__ == '__main__':
    assert S.CG3
    L = {}
    for p in sorted(glob.glob('/tmp/lchx/lc_hourx_*.json.gz')):
        for s, v in json.load(gzip.open(p, 'rt')).items():
            fi = v['f'].index('interactions'); th = np.array(v['t'], np.int64) // 3600; x = np.array([r[fi] if r[fi] is not None else 0.0 for r in v['v']], float); L[s] = (th, np.r_[0, np.cumsum(x)])
    TR = G.trades(); hits = []
    for lab, T in TR.items():
        T = T.reset_index(drop=True); f = np.full(len(T), np.nan)
        for k, (s, t) in enumerate(zip(T.s.values, T.t.values)):
            v = L.get(s)
            if v is None:
                continue
            th, cs = v; i = np.searchsorted(th, t, 'left')                       # години строго до години входу
            if i < 192 or th[i - 1] < t - 2 or th[i - 192] < t - 200:
                continue
            a = cs[i] - cs[i - 24]; b = (cs[i - 24] - cs[i - 192]) / 7
            if b > 0:
                f[k] = a / b
        ok = np.isfinite(f); r = T.r.values; t = T.t.values
        if ok.sum() < 150:
            print('%-10s мало угод із соцданими (%d)' % (lab, ok.sum())); continue
        q1, q2 = np.quantile(f[ok], [1 / 3, 2 / 3]); lo = ok & (f <= q1); hi = ok & (f >= q2); mid = (t[ok].min() + t[ok].max()) // 2; h2 = t >= mid; dd, tt = G.tdiff(r, t, lo, hi)
        d1 = r[hi & ~h2].mean() - r[lo & ~h2].mean(); d2 = r[hi & h2].mean() - r[lo & h2].mean(); enough = min((hi & ~h2).sum(), (lo & ~h2).sum(), (hi & h2).sum(), (lo & h2).sum()) >= 30; hit = enough and d1 * d2 > 0 and abs(tt) >= 3
        print('%-10s угод із соцданими %4d; гомін: третини %.2f / %.2f | ГУЧНО: %+6.2f / %+6.2f%% (n %3d / %3d) | ТИХО: %+6.2f / %+6.2f%% (n %3d / %3d) | різниця %+6.2f / %+6.2f пп, t %+.1f%s%s' % (
            lab, ok.sum(), q1, q2, r[hi & ~h2].mean() * 100, r[hi & h2].mean() * 100, (hi & ~h2).sum(), (hi & h2).sum(), r[lo & ~h2].mean() * 100, r[lo & h2].mean() * 100, (lo & ~h2).sum(), (lo & h2).sum(), d1 * 100, d2 * 100, tt, '' if enough else '  (мало угод)', '  ← ЗАРАХОВАНО' if hit else ''))
        if hit:
            hits.append(lab)
    print('\nЗараховано:', hits or 'нічого')
