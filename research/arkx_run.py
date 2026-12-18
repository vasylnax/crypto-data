"""ARKX (HYPOTHESES.md 18.12.2026 13:25): незалежна перевірка «монети заходять на біржі → шорт» на добових потоках Arkham (у $, як частка капіталізації).
ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/arkx_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, ws2_search as W, wh_run as WH

if __name__ == '__main__':
    assert S.CG3
    F = WH.flows(); SUP = S.supply_hist(); names = S.all_names()
    W.NEW = []; X, O, ci, t, yr, tr, te, tix, base = W.prep(); n = len(t); x30 = np.full(n, np.nan); x28 = np.full(n, np.nan); src = [np.load('/tmp/ws3/%s.npz' % k) for k in ('nf', 'nf2')]; hold = np.load('/tmp/ws3/hold2.npz')['net'] > 0
    a_ = np.searchsorted(ci, np.arange(len(names)), 'left'); b_ = np.searchsorted(ci, np.arange(len(names)), 'right'); cov = 0
    for c, sym in enumerate(names):
        fl = F.get(sym); fl = F.get(sym.replace('USDT', '')) if fl is None else fl; sup = SUP.get(sym)
        if fl is None or sup is None or not len(sup) or b_[c] <= a_[c]:
            continue
        df = S.load_st(sym); px = df['c']; d0 = int(fl.index[0].value // 86400_000_000_000); d1 = int(fl.index[-1].value // 86400_000_000_000); days = np.arange(d0, d1 + 1)
        net = pd.Series((fl.inn - fl.out).values, index=(fl.index.values.astype('datetime64[D]').astype(np.int64))).groupby(level=0).sum().reindex(days).fillna(0.0).values
        sv = sup.reindex(range(int(sup.index.min()), int(sup.index.max()) + 1)).ffill(limit=5).reindex(days).values; pc = px.reindex(days * 24 + 23).values; cap = sv * pc
        r = np.where((cap > 0) & np.isfinite(cap), net / cap, np.nan); ok = np.isfinite(r).astype(float); cs = np.r_[0, np.cumsum(np.nan_to_num(r))]; cn = np.r_[0, np.cumsum(ok)]
        tt = t[a_[c]:b_[c]]; day = tt // 24; i = day - d0                       # дні [i−N, i−1] — повні дні до рядка
        for N, arr in ((30, x30), (28, x28)):
            good = (i - N >= 0) & (i <= len(days)); v = np.full(len(tt), np.nan); ii = i[good]; cnt = cn[ii] - cn[ii - N]; v[good] = np.where(cnt >= 21, cs[ii] - cs[ii - N], np.nan); arr[a_[c]:b_[c]] = v
        cov += 1
    known = np.isfinite(x30); print('монет Arkham у панелі %d; рядків з ознакою %d (%.0f%% панелі); з них поза наборами власників («чужі») %d; частка рядків із x30 >= 1.524 пп: %.1f%%; третини x30: %s' % (
        cov, known.sum(), known.mean() * 100, (known & ~hold).sum(), (x30[known] >= .01524).mean() * 100, [round(float(q), 4) for q in np.nanquantile(x30, [1 / 3, 2 / 3])]))
    np.savez('/tmp/ws3/arkx.npz', x30=x30.astype(np.float32), x28=x28.astype(np.float32))
    def col(f):
        if f in X:
            return X[f]
        for z in src:
            if f in z.files:
                return z[f]
        raise KeyError(f)
    ge = lambda v, th: np.nan_to_num(v, nan=-np.inf) >= th
    def cmp(m1, m0, e, per):
        res = []
        for m in (m1, m0):
            idx = S.dedup_rows(ci, t, np.flatnonzero(m & per), 168); res.append((idx, O[-1][idx, e].astype(float)))
        (i1, v1), (i0, v0) = res
        if len(v1) < 15 or len(v0) < 15:
            return len(v1), len(v0), np.nan, np.nan, np.nan
        a = pd.Series(v1).groupby(t[i1] // 168).mean(); b = pd.Series(v0).groupby(t[i0] // 168).mean(); d = (a - b).dropna()
        return len(v1), len(v0), v1.mean() * 100, v0.mean() * 100, (d.mean() / (d.std(ddof=1) / np.sqrt(len(d))) if len(d) >= 8 and d.std(ddof=1) > 0 else np.nan)
    full = tr | te; eN = S.exit_index(-1, .5, .15, 336); eK = S.exit_index(-1, .5, 1e9, 336); print('виходи:', S.exit_names(-1)[eN], '|', S.exit_names(-1)[eK])
    T = (('T1, двійник N22: натовп z >= 1.644 і x30 >= +1.524 пп', ge(col('crowd_z'), 1.644), x30, .01524, eN), ('T2, двійник K40: спот/ф\'ючерс >= 0.3128 і x28 >= +1.983 пп', ge(col('spot_share'), .3128), x28, .01983, eK),
         ('T3, сама ознака x30 >= +1.524 пп', np.ones(n, bool), x30, .01524, eN))
    for lab, oth, xx, th, e in T:
        print(lab)
        for sub, um in (('усі монети Arkham', np.ones(n, bool)), ('лише «чужі» монети', ~hold)):
            for pl, per in (('навчання', tr), ('останній рік', te), ('весь період', full)):
                kn = np.isfinite(xx) & oth & um; n1, n0, a, b, tt_ = cmp(kn & (xx >= th), kn & (xx < th), e, per)
                print('   %-20s %-12s з припливом n %4d %+6.2f%% | без n %5d %+6.2f%% | різниця %+5.2f в.п., t %+.1f' % (sub, pl, n1, a, n0, b, a - b, tt_))
