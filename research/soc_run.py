"""SOC (HYPOTHESES.md 11.12.2026): погодинний сплеск соцактивності LunarCrush. Дані: гілка bt-lch → /tmp/lch/lc_hour.json.gz. ST_SUP=cg3 python3 research/soc_run.py"""
import os, sys, glob, gzip, json, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S

HZ = (4, 24, 72)

if __name__ == '__main__':
    assert S.CG3
    L = {}
    for p in (sorted(glob.glob('/tmp/lchx/lc_hourx_*.json.gz')) if os.environ.get('SOC_YEAR') else ['/tmp/lch/lc_hour.json.gz']):
        L.update(json.load(gzip.open(p, 'rt')))
    NEED = 200 if os.environ.get('SOC_YEAR') else 60; acc = {h: [] for h in HZ}; ev = []; tmin = min(v['t'][0] for v in L.values()) // 3600
    for s in S.all_names():
        df = S.load_st(s); df = df.loc[:df.c.last_valid_index()]
        if int(df.index[-1]) < tmin + 200:
            continue
        df = df.loc[tmin - 30:]; c = df.c.values.astype(float); n = len(c); g = df.index.values; t0 = int(g[0]); F = {}
        for h in HZ:
            f = np.full(n, np.nan)
            if n > h:
                f[:n - h] = c[h:] / c[:n - h] - 1
            F[h] = f; ok = np.isfinite(f); acc[h].append(pd.Series(f[ok].astype(np.float32), index=g[ok]))
        v = L.get(s)
        if not v:
            continue
        fi = v['f'].index('interactions'); fp = v['f'].index('posts_created'); th = np.array(v['t']) // 3600; x = np.array([r[fi] if r[fi] is not None else np.nan for r in v['v']], float); p = np.array([r[fp] if r[fp] is not None else 0 for r in v['v']], float)
        med = pd.Series(x).rolling(168, min_periods=100).median().shift(1).values
        for mult in (5, 10):
            last = -10 ** 9
            for k in np.flatnonzero((x >= mult * med) & (med > 0) & (p >= 5)):
                i = int(th[k]) + 1 - t0                                   # вхід за закриттям наступної години
                if th[k] - last < 72 or i < 25 or i >= n or not (c[i] > 0) or not (c[i - 24] > 0):
                    continue
                last = th[k]; ev.append((mult, s, int(g[i]), x[k] / med[k], c[i] / c[i - 24] - 1) + tuple(F[h][i] for h in HZ))
    E = pd.DataFrame(ev, columns=['m', 's', 't', 'ratio', 'pre24'] + ['f%d' % h for h in HZ]); MK = {h: pd.concat(acc[h]).groupby(level=0).mean() for h in HZ}
    for h in HZ:
        E['x%d' % h] = E['f%d' % h] - MK[h].reindex(E.t.values).values
    mid = (E.t.min() + E.t.max()) // 2; E['h2'] = E.t >= mid; hits = []
    print('подій: %s; період %s … %s' % (E.m.value_counts().to_dict(), pd.Timestamp(E.t.min() * 3600, unit='s').date(), pd.Timestamp(E.t.max() * 3600, unit='s').date()))
    for mult in (5, 10):
        g = E[E.m == mult]; print('\nВзаємодії >= %d× від звичного: подій %d, монет %d; ціна за 24 год до події: середня %+.1f%%, медіана %+.1f%%' % (mult, len(g), g.s.nunique(), g.pre24.mean() * 100, g.pre24.median() * 100))
        for lab, q in (('усі', g), ('ціна вже виросла >= +20%', g[g.pre24 >= .2]), ('ціна тиха (±10%)', g[g.pre24.abs() < .1]), ('ціна впала <= −10%', g[g.pre24 <= -.1])):
            a = q[~q.h2]; b = q[q.h2]
            if min(len(a), len(b)) < 20:
                print('   %-26s мало подій (%d / %d)' % (lab, len(a), len(b))); continue
            out = '   %-26s n %4d / %4d |' % (lab, len(a), len(b)); ok = False
            for h, thr in ((4, None), (24, .01), (72, .02)):
                v = q['x%d' % h].dropna(); w = pd.DataFrame({'v': v - v.mean(), 'g': q.loc[v.index].t // 24}).groupby('g').v.sum().values; t = v.mean() / max(np.sqrt((w ** 2).sum()) / len(v), 1e-12); ma, mb = a['x%d' % h].mean(), b['x%d' % h].mean()
                out += ' %d год: %+5.2f / %+5.2f%% (t %+.1f) |' % (h, ma * 100, mb * 100, t)
                if thr and min(len(a), len(b)) >= NEED and ma * mb > 0 and min(abs(ma), abs(mb)) >= thr and abs(t) >= 3:
                    ok = True
            print(out + ('  ← ЗАРАХОВАНО' if ok else ''))
            if ok:
                hits.append((mult, lab))
    print('\nЗараховано:', hits or 'нічого')
