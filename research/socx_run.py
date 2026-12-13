"""SOCX (HYPOTHESES.md 13.12.2026): вихід із L1 при сплеску згадок LunarCrush. ST_SUP=cg3 python3 research/socx_run.py"""
import os, sys, glob, gzip, json, pickle, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np
import st_lib as S, lstop6_run as X

if __name__ == '__main__':
    L = {}
    for p in sorted(glob.glob('/tmp/lchx/lc_hourx_*.json.gz')):
        for s, v in json.load(gzip.open(p, 'rt')).items():
            fi = v['f'].index('interactions'); th = np.array(v['t'], np.int64) // 3600; x = np.array([r[fi] if r[fi] is not None else 0.0 for r in v['v']], float); L[s] = (th, np.r_[0, np.cumsum(x)])
    REC = pickle.load(open('/tmp/ws3/lstop6_rec.pkl', 'rb')); names = S.all_names(); cache = {}; rows = []
    for k, r in enumerate(REC):
        s = names[r['ci']]; v = L.get(s); base = X.sim(r, .34); t = r['t']
        if v is None:
            continue
        th, cs = v; i = np.searchsorted(th, t, 'left')
        if i < 192 or th[i - 1] < t - 2 or th[i - 192] < t - 200:
            continue
        b = (cs[i - 24] - cs[i - 192]) / 7
        if b <= 0:
            continue
        if s not in cache:
            cache[s] = S.load_st(s)
        df = cache[s]; jb = base[1] - r['ti'] - 1; alt = {}
        for K in (3, 5, 10):
            res = base
            for j in range(24, min(int(jb), r['n'] - 1)):
                h = t + j; ii = np.searchsorted(th, h, 'right')
                if ii < 25 or th[ii - 1] < h - 2:
                    continue
                if cs[ii] - cs[ii - 24] >= K * b:
                    q = df.index.searchsorted(r['ti'] + j + 1)
                    if q < len(df):
                        px = df.c.values[min(q, len(df) - 1)]; res = (X.USD * (px / r['e'] - 1) - S.COST * X.USD - X.USD * r['Pd'][j], r['ti'] + j + 1, 'згадки')
                    break
            alt[K] = res
        rows.append((t, r['ci'], base, alt))
    T = np.array([x[0] for x in rows]); split = int(np.median(T)); h2 = T >= split; b = np.array([x[2][0] for x in rows]); wb = np.array([x[2][2] for x in rows])
    print('сигналів L1 із соцданими %d із %d | без виходу: на сигнал $%+.0f / $%+.0f, стопів %d, мінусових %d, тейків %d' % (len(rows), len(REC), b[~h2].mean(), b[h2].mean(), (wb == 'стоп').sum(), (b < 0).sum(), (wb == 'тейк').sum()))
    sb = X.stat(X.slots([(x[0], x[1], x[2][0], x[2][1], k) for k, x in enumerate(rows)]), split); print('з місцями без виходу: $ %+.0f / %+.0f, просадка $%.0f, угод %d' % sb)
    for K in (3, 5, 10):
        a = np.array([x[3][K][0] for x in rows]); wa = np.array([x[3][K][2] for x in rows]); d = a - b; ex = wa == 'згадки'
        sa = X.stat(X.slots([(x[0], x[1], x[3][K][0], x[3][K][1], k) for k, x in enumerate(rows)]), split)
        print('K = %2d: вихід спрацював у %d угодах (з них були б тейком %d, стопом %d) | різниця на сигнал $%+.1f (t %+.2f), половини $%+.1f / $%+.1f | стопів %d, мінусових %d, тейків %d | з місцями $ %+.0f / %+.0f, просадка $%.0f' % (
            K, ex.sum(), ((wb == 'тейк') & ex).sum(), ((wb == 'стоп') & ex).sum(), d.mean(), S.tweek(d, T), d[~h2].mean(), d[h2].mean(), (wa == 'стоп').sum(), (a < 0).sum(), (wa == 'тейк').sum(), sa[0], sa[1], sa[2]))
