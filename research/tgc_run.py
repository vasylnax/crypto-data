"""TGC (HYPOTHESES.md 11.12.2026): активність власних каналів монет. Дані: гілки bt-tgc-0..11 → /tmp/tgc/coins_*.json.gz. ST_SUP=cg3 python3 research/tgc_run.py"""
import os, sys, glob, gzip, json, calendar, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S

HZ = (72, 168)


def tclu(v, t):
    q = pd.DataFrame({'v': v - v.mean(), 'g': t // 168}).groupby('g').v.sum().values
    return v.mean() / max(np.sqrt((q ** 2).sum()) / len(v), 1e-12)


def main():
    CH = {}
    for p in sorted(glob.glob('/tmp/tgc/coins_*.json.gz')):
        for s, v in json.load(gzip.open(p, 'rt')).items():
            ts = sorted(calendar.timegm(pd.Timestamp(x[1]).timetuple()) // 3600 for x in (v.get('posts') or []) if x[1])
            if len(ts) >= 10:
                CH[s] = np.array(ts)
    print('каналів із >= 10 постами: %d, постів %d' % (len(CH), sum(len(v) for v in CH.values())))
    names = S.all_names(); ev = []; t_end = max(v.max() for v in CH.values())
    for s, t in CH.items():
        lastA = -10 ** 9
        for i in range(len(t)):
            n3 = ((t <= t[i]) & (t > t[i] - 72)).sum(); n30 = ((t <= t[i] - 72) & (t > t[i] - 72 - 720)).sum()
            if n3 >= 4 and n3 >= 3 * n30 / 10 and t[i] - t[0] >= 40 * 24 and t[i] - lastA >= 14 * 24:
                lastA = t[i]; ev.append(('A сплеск активності каналу', s, int(t[i])))
        lastB = -10 ** 9; gaps = list(zip(t[:-1], t[1:])) + [(t[-1], t_end)]
        for a, b in gaps:
            te = a + 21 * 24
            if b - a >= 21 * 24 and te <= t_end and ((t <= a) & (t > a - 60 * 24)).sum() >= 8 and te - lastB >= 60 * 24:
                lastB = te; ev.append(('B тиша 21 добу після активності', s, int(te)))
    E = pd.DataFrame(ev, columns=['k', 's', 't']); acc = {h: [] for h in HZ}; rows = []; need = E.groupby('s')
    for s in names:
        df = S.load_st(s); df = df.loc[:df.c.last_valid_index()]; c = df.c.values; n = len(c); g = df.index.values; t0 = int(g[0]); F = {}
        for h in HZ:
            f = np.full(n, np.nan)
            if n > h:
                f[:n - h] = c[h:] / c[:n - h] - 1
            F[h] = f; ok = np.isfinite(f); acc[h].append(pd.Series(f[ok].astype(np.float32), index=g[ok]))
        if s in need.groups:
            for k, t in need.get_group(s)[['k', 't']].values:
                i = int(t) - t0
                if i < 73 or i >= n or not (c[i] > 0) or not (c[i - 72] > 0):
                    continue
                rows.append((k, s, int(t), c[i] / c[i - 72] - 1) + tuple(F[h][i] for h in HZ))
    R = pd.DataFrame(rows, columns=['k', 's', 't', 'pre72'] + ['f%d' % h for h in HZ]); MK = {h: pd.concat(acc[h]).groupby(level=0).mean() for h in HZ}; hits = []
    for h in HZ:
        R['x%d' % h] = R['f%d' % h] - MK[h].reindex(R.t.values).values
    for k, g in R.groupby('k'):
        te = g.t >= S.T_L; print('\n%s: подій %d (навчання %d, останній рік %d), монет %d; рух за 72 год ДО події: %+.1f%% (медіана %+.1f%%)' % (k, len(g), (~te).sum(), te.sum(), g.s.nunique(), g.pre72.mean() * 100, g.pre72.median() * 100))
        for h in HZ:
            v = g['x%d' % h]; ok = v.notna(); a = v[ok & ~te]; b = v[ok & te]; t = tclu(v[ok].values, g.t[ok].values); thr = {72: .02, 168: .03}[h]
            hit = bool(len(a) >= 60 and len(b) >= 60 and a.mean() * b.mean() > 0 and min(abs(a.mean()), abs(b.mean())) >= thr and abs(t) >= 3)
            print('   %3d год: надлишок %+6.2f%% / %+6.2f%% (t %+.1f) | у плюсі %2.0f%% / %2.0f%% | n %d / %d%s' % (h, a.mean() * 100, b.mean() * 100, t, (a > 0).mean() * 100, (b > 0).mean() * 100, len(a), len(b), '  ← ЗАРАХОВАНО' if hit else ''))
            if hit:
                hits.append((k, h))
    print('\nЗараховано:', hits or 'нічого')


if __name__ == '__main__':
    assert S.CG3; main()
