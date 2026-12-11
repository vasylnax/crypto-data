"""TVL (HYPOTHESES.md 11.12.2026): TVL DefiLlama як фільтр п'яти правил і як окрема подія. Дані: bt-tvl → /tmp/tvl/tvl.json.gz. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/tvl_run.py"""
import os, sys, gzip, json, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, cgx_run as G

if __name__ == '__main__':
    assert S.CG3
    TV = {s: pd.Series(v['v'], index=v['d'], dtype=float).groupby(level=0).last() for s, v in json.load(gzip.open('/tmp/tvl/tvl.json.gz', 'rt')).items()}; SUP = S.supply_hist()
    TV = {s: v.reindex(range(int(v.index.min()), int(v.index.max()) + 1)).ffill(limit=3) for s, v in TV.items()}
    print('монет із TVL: %d; із TVL >= $10 млн зараз: %d' % (len(TV), sum(v.iloc[-1] >= 1e7 for v in TV.values())))
    # 1) фільтр п'яти правил
    TR = G.trades(); px = {}
    for lab, T in TR.items():
        T = T.reset_index(drop=True); f30 = np.full(len(T), np.nan); mt = np.full(len(T), np.nan)
        for s, ix in T.groupby('s').indices.items():
            tv = TV.get(s)
            if tv is None:
                continue
            if s not in px:
                df = S.load_st(s); px[s] = pd.Series(df.c.values, index=df.index.values)
            sp = SUP.get(s)
            for k in ix:
                t = int(T.t.values[k]); d = t // 24 - 1; a = tv.get(d); b = tv.get(d - 30)
                if a and b and a > 1e6 and b > 1e6:
                    f30[k] = a / b - 1
                    c = px[s].get(t); q = sp.get(d) if sp is not None else None
                    if c and q and c > 0 and q > 0:
                        mt[k] = np.log10(c * q / a)
        r = T.r.values; t = T.t.values; te = t >= S.T_L
        for nm, f in (('зміна TVL за 30 діб', f30), ('капіталізація / TVL (log10)', mt)):
            ok = np.isfinite(f)
            if ok.sum() < 150:
                print('%-14s %-28s мало угод із TVL (%d)' % (lab[:14], nm, ok.sum())); continue
            q1, q2 = np.quantile(f[ok & ~te] if (ok & ~te).sum() >= 60 else f[ok], [1 / 3, 2 / 3]); lo = ok & (f <= q1); hi = ok & (f >= q2); dd, tt = G.tdiff(r, t, lo, hi)
            d1 = r[hi & ~te].mean() - r[lo & ~te].mean(); d2 = r[hi & te].mean() - r[lo & te].mean(); enough = min((hi & ~te).sum(), (lo & ~te).sum(), (hi & te).sum(), (lo & te).sum()) >= 30
            print('%-14s %-28s n %4d | третини %.2f / %.2f | ВИСОКЕ: %+6.2f / %+6.2f%% (n %3d / %3d) | НИЗЬКЕ: %+6.2f / %+6.2f%% (n %3d / %3d) | різниця %+6.2f / %+6.2f пп, t %+.1f%s%s' % (
                lab[:14], nm, ok.sum(), q1, q2, r[hi & ~te].mean() * 100, r[hi & te].mean() * 100, (hi & ~te).sum(), (hi & te).sum(), r[lo & ~te].mean() * 100, r[lo & te].mean() * 100, (lo & ~te).sum(), (lo & te).sum(), d1 * 100, d2 * 100, tt,
                '' if enough else '  (мало угод)', '  ← ЗАРАХОВАНО' if enough and d1 * d2 > 0 and abs(tt) >= 3 else ''))
    # 2) окрема подія: TVL за 7 діб >= +30%
    acc = {h: [] for h in (168, 720)}; ev = []
    for s in S.all_names():
        df = S.load_st(s); df = df.loc[:df.c.last_valid_index()]; c = df.c.values.astype(float); n = len(c); g = df.index.values; t0 = int(g[0]); F = {}
        for h in (168, 720):
            f = np.full(n, np.nan)
            if n > h:
                f[:n - h] = c[h:] / c[:n - h] - 1
            F[h] = f; ok = np.isfinite(f); acc[h].append(pd.Series(f[ok].astype(np.float32), index=g[ok])[::6])
        tv = TV.get(s)
        if tv is None:
            continue
        gr = (tv / tv.shift(7) - 1).shift(1); big = tv.shift(1) >= 1e7; last = -10 ** 9
        for d in gr.index[(gr >= .30) & big]:
            i = int(d) * 24 - t0
            if d - last < 30 or i < 24 or i >= n:
                continue
            last = d; ev.append((s, int(d) * 24, gr[d], F[168][i], F[720][i]))
    E = pd.DataFrame(ev, columns=['s', 't', 'gr', 'f168', 'f720']); te = E.t >= S.T_L; print('\nПодія «TVL за 7 діб >= +30%%»: %d (навчання %d, останній рік %d), монет %d' % (len(E), (~te).sum(), te.sum(), E.s.nunique()))
    for h in (168, 720):
        M = pd.concat(acc[h]).groupby(level=0).mean(); M = M.reindex(range(int(M.index.min()), int(M.index.max()) + 1)).interpolate(limit=6); x = E['f%d' % h] - M.reindex(E.t.values).values; ok = x.notna()
        w = pd.DataFrame({'v': x[ok] - x[ok].mean(), 'g': E.t[ok] // 168}).groupby('g').v.sum().values; tt = x[ok].mean() / max(np.sqrt((w ** 2).sum()) / ok.sum(), 1e-12)
        print('   %2d діб: надлишок %+6.2f%% / %+6.2f%% (t %+.1f), у плюсі %2.0f%% / %2.0f%%, n %d / %d' % (h // 24, x[ok & ~te].mean() * 100, x[ok & te].mean() * 100, tt, (x[ok & ~te] > 0).mean() * 100, (x[ok & te] > 0).mean() * 100, (ok & ~te).sum(), (ok & te).sum()))
