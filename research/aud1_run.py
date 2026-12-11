"""AUD-1, AUD-2 (HYPOTHESES.md 11.12.2026): усі ознаки панелі як фільтр на вході й як передвісник стопа для L1 (0.40), LF, CR, v2; пам'ять монети.
ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/aud1_run.py"""
import os, sys, pickle, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np
import st_lib as S, ws2_search as W, l1a_run as A, cgx_run as G

INF = np.inf


def main():
    X, OL, OS, ci, t = W.load(); names = np.array(S.all_names()); nn = lambda k, d: np.nan_to_num(X[k], nan=d)
    a_ = np.searchsorted(ci, np.arange(len(names)), 'left'); b_ = np.searchsorted(ci, np.arange(len(names)), 'right')

    def row(c, tt):
        a, b = a_[c], b_[c]
        if a == b:
            return -1
        j = np.searchsorted(t[a:b], tt, 'right') - 1
        return a + j if j >= 0 and tt - t[a + j] <= 6 else -1

    R = {}
    for lab, m, O, e in (('LF лонг', (nn('loi', INF) <= 6.5383) & (nn('lcap', INF) <= 8.01) & (nn('fsum168', -INF) >= .287), OL, S.exit_index(1, .5, 1., 720)),
                         ('CR шорт', (nn('crowd', -INF) >= 2.873) & (nn('loi', -INF) >= 7.1004), OS, S.exit_index(-1, .5, .5, 720))):
        idx = S.dedup_rows(ci, t, np.flatnonzero(m & np.isfinite(O[:, e])), 168); R[lab] = dict(row=idx, c=ci[idx].astype(int), t=t[idx].astype(np.int64), r=O[idx, e].astype(float), stop=.45, thr=.02, gap=720, split=S.T_L)
    del OL, OS
    H = A.load(); E = A.ev_bot(H, A.mask(H, om=.4)); E = E[np.isfinite(E.o1.values)]
    R['L1 лонг (0.40)'] = dict(row=np.array([row(int(c), int(x)) for c, x in zip(E.ci.values, E.t.values)]), c=E.ci.values.astype(int), t=E.t.values.astype(np.int64), r=E.o1.values.astype(float), stop=.29, thr=.02, gap=720, split=int(np.median(E.t.values)))
    T = G.s1b(); cm = {n: i for i, n in enumerate(names)}; T = T[T.s.isin(list(cm))]; cc = T.s.map(cm).values.astype(int)
    R['v2 шорт'] = dict(row=np.array([row(int(c), int(x)) for c, x in zip(cc, T.t.values)]), c=cc, t=T.t.values.astype(np.int64), r=T.r.values.astype(float), stop=.07, thr=.004, gap=72, split=S.T_L)
    FE = list(S.FEAT); FN = dict(S.FN); FN.update(spot_rel='спот-обсяг за добу / тижневий', spot_share='спот-обсяг / обсяг фʼючерсу'); cache = {}; OUT = {}
    for lab, d in R.items():
        n = len(d['r']); F = {f: np.where(d['row'] >= 0, X[f][np.maximum(d['row'], 0)], np.nan).astype(float) for f in FE}; sr = np.full(n, np.nan); ss = np.full(n, np.nan)
        for k in range(n):
            c = d['c'][k]
            if c not in cache:
                df = S.load_st(names[c]); cache[c] = (int(df.index[0]), np.r_[0, np.cumsum(np.nan_to_num(df.sqv.values.astype(float)))], np.r_[0, np.cumsum(np.nan_to_num(df.qv.values.astype(float)))])
            t0, cs, cq = cache[c]; i = int(d['t'][k]) - t0 + 1
            if i >= 192 and i < len(cs):
                s24 = cs[i] - cs[i - 24]; s7 = (cs[i - 24] - cs[i - 192]) / 7; q24 = cq[i] - cq[i - 24]
                if s7 > 0 and s24 > 0:
                    sr[k] = s24 / s7
                if q24 > 0 and s24 > 0:
                    ss[k] = s24 / q24
        F['spot_rel'] = sr; F['spot_share'] = ss; d['F'] = F
        r, tt = d['r'], d['t']; disc = tt < d['split']; conf = ~disc; y = (r <= -d['stop']).astype(float)
        print('\n=== %s: угод %d (розкриття %d, підтвердження %d); на угоду %+.2f%% / %+.2f%%; стопів %.0f%% / %.0f%%; рядок панелі знайдено для %.0f%%' % (
            lab, n, disc.sum(), conf.sum(), r[disc].mean() * 100, r[conf].mean() * 100, y[disc].mean() * 100, y[conf].mean() * 100, (d['row'] >= 0).mean() * 100))
        for nm, out, thr in (('ДОХІД', r, d['thr']), ('СТОП', y, 0.0)):
            rows = []; ntest = 0
            for f in F:
                x = F[f]; ok = np.isfinite(x)
                if (ok & disc).sum() < 90 or (ok & conf).sum() < 90:
                    continue
                q1, q2 = np.quantile(x[ok & disc], [1 / 3, 2 / 3])
                if not (q2 > q1):
                    continue
                lo = ok & (x <= q1); hi = ok & (x >= q2)
                if min((lo & disc).sum(), (hi & disc).sum(), (lo & conf).sum(), (hi & conf).sum()) < 30:
                    continue
                ntest += 1; dd, td = G.tdiff(out[disc], tt[disc], lo[disc], hi[disc]); dc, tc = G.tdiff(out[conf], tt[conf], lo[conf], hi[conf])
                sel = abs(td) >= 2.5 and abs(dd) / 100 >= thr; ok2 = sel and dd * dc > 0 and tc * np.sign(td) >= 2.0 and abs(dc) >= .5 * abs(dd)
                rows.append((abs(td), f, q1, q2, out[lo & disc].mean(), out[hi & disc].mean(), out[lo & conf].mean(), out[hi & conf].mean(), td, tc, sel, ok2, (lo & disc).sum(), (hi & conf).sum()))
            rows.sort(reverse=True); S_ = [x for x in rows if x[10]]; print('  %s: ознак перевірено %d, відбір на розкритті пройшли %d, підтверджено %d' % (nm, ntest, len(S_), sum(x[11] for x in S_)))
            for x in (S_ if S_ else rows[:2]):
                print('     %s %-34s третини %.3g / %.3g | НИЗ %+7.2f / %+7.2f | ВЕРХ %+7.2f / %+7.2f | t %+.1f / %+.1f%s' % (
                    '•' if x[10] else '·', FN.get(x[1], x[1])[:34], x[2], x[3], x[4] * 100, x[6] * 100, x[5] * 100, x[7] * 100, x[8], x[9], '  ← ПІДТВЕРДЖЕНО' if x[11] else ('' if x[10] else '  (найближче, відбір не пройшло)')))
            OUT[(lab, nm)] = [(x[1], x[2], x[3], x[8], x[9], x[10], x[11]) for x in rows]
        # пам'ять монети
        prev = np.full(n, np.nan); o = np.lexsort((tt, d['c']))
        for k in range(1, n):
            i = o[k]; j = k - 1
            while j >= 0 and d['c'][o[j]] == d['c'][i]:
                if tt[o[j]] <= tt[i] - d['gap']:
                    prev[i] = y[o[j]]; break
                j -= 1
        a = prev == 0; b = prev == 1
        if min((a & disc).sum(), (b & disc).sum(), (a & conf).sum(), (b & conf).sum()) >= 15:
            dd, tall = G.tdiff(r, tt, a, b); print('  ПАМʼЯТЬ МОНЕТИ: після стопа по цій монеті %+.2f / %+.2f%% (n %d / %d) | після не-стопа %+.2f / %+.2f%% (n %d / %d) | перша угода по монеті %+.2f / %+.2f%% | t різниці %+.1f' % (
                r[b & disc].mean() * 100, r[b & conf].mean() * 100, (b & disc).sum(), (b & conf).sum(), r[a & disc].mean() * 100, r[a & conf].mean() * 100, (a & disc).sum(), (a & conf).sum(),
                r[np.isnan(prev) & disc].mean() * 100, r[np.isnan(prev) & conf].mean() * 100, tall))
        else:
            print('  ПАМʼЯТЬ МОНЕТИ: мало повторних угод (після стопа %d / %d)' % ((b & disc).sum(), (b & conf).sum()))
    pickle.dump(dict(R={k: {a: v for a, v in d.items()} for k, d in R.items()}, OUT=OUT), open('/tmp/ws3/aud1.pkl', 'wb'))


if __name__ == '__main__':
    assert S.CG3; main()
