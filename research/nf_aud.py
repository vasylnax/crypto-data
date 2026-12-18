"""NF-1 (HYPOTHESES.md 11.12.2026): нові похідні ознаки як фільтр і передвісник стопа для L1 (0.40), LF, CR, PS, v2. Спершу nf_build.py.
ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/nf_aud.py"""
import os, sys, pickle, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np
import st_lib as S, ws2_search as W, l1a_run as A, cgx_run as G, nf_build as NB, nf2_build as N2, at_build as AT, cz_build as CZ, hold_build as HB, wal_build as WL, wk_build as WK, nam_build as NAMB

SET = os.environ.get('NF_SET', 'nf'); NFN = {'nf': NB.NFN, 'nf2': N2.NFN, 'at': AT.NFN, 'cz': CZ.NFN, 'hold': HB.NFN, 'hold2': HB.NFN, 'wal': WL.NFN, 'wk': WK.NFN, 'nam': NAMB.NFN}[SET]

INF = np.inf

if __name__ == '__main__':
    assert S.CG3
    X, OL, OS, ci, t = W.load(); names = np.array(S.all_names()); nn = lambda k, d: np.nan_to_num(X[k], nan=d); NF = dict(np.load('/tmp/ws3/%s.npz' % SET))
    a_ = np.searchsorted(ci, np.arange(len(names)), 'left'); b_ = np.searchsorted(ci, np.arange(len(names)), 'right')

    def row(c, tt):
        a, b = a_[c], b_[c]
        if a == b:
            return -1
        j = np.searchsorted(t[a:b], tt, 'right') - 1
        return a + j if j >= 0 and tt - t[a + j] <= 6 else -1

    R = {}
    for lab, m, O, e, stop in (('LF лонг', (nn('loi', INF) <= 6.5383) & (nn('lcap', INF) <= 8.01) & (nn('fsum168', -INF) >= .287), OL, S.exit_index(1, .5, 1., 720), .45),
                               ('CR шорт', (nn('crowd', -INF) >= 2.873) & (nn('loi', -INF) >= 7.1004), OS, S.exit_index(-1, .5, .5, 720), .45),
                               ('PS шорт', (nn('dtop24', -INF) >= .2069) & (nn('snet24', INF) <= -.04195) & (nn('npump90', -INF) >= 3), OS, S.exit_index(-1, .5, .15, 336), .45)):
        idx = S.dedup_rows(ci, t, np.flatnonzero(m & np.isfinite(O[:, e])), 168); R[lab] = dict(row=idx, c=ci[idx].astype(int), t=t[idx].astype(np.int64), r=O[idx, e].astype(float), stop=stop, thr=.02, split=S.T_L)
    del OL, OS
    H = A.load(); E = A.ev_bot(H, A.mask(H, om=.4)); E = E[np.isfinite(E.o1.values)]
    R['L1 лонг (0.40)'] = dict(row=np.array([row(int(c), int(x)) for c, x in zip(E.ci.values, E.t.values)]), c=E.ci.values.astype(int), t=E.t.values.astype(np.int64), r=E.o1.values.astype(float), stop=.29, thr=.02, split=int(np.median(E.t.values)))
    T = G.s1b(); cm = {n: i for i, n in enumerate(names)}; T = T[T.s.isin(list(cm))]; cc = T.s.map(cm).values.astype(int)
    R['v2 шорт'] = dict(row=np.array([row(int(c), int(x)) for c, x in zip(cc, T.t.values)]), c=cc, t=T.t.values.astype(np.int64), r=T.r.values.astype(float), stop=.07, thr=.004, split=S.T_L); OUT = {}
    for lab, d in R.items():
        F = {f: np.where(d['row'] >= 0, NF[f][np.maximum(d['row'], 0)], np.nan).astype(float) for f in NFN}; d['F'] = F
        r, tt = d['r'], d['t']; disc = tt < d['split']; conf = ~disc; y = (r <= -d['stop']).astype(float)
        print('\n=== %s: угод %d (розкриття %d, підтвердження %d); на угоду %+.2f%% / %+.2f%%; стопів %.0f%% / %.0f%%' % (lab, len(r), disc.sum(), conf.sum(), r[disc].mean() * 100, r[conf].mean() * 100, y[disc].mean() * 100, y[conf].mean() * 100))
        for nm, out, thr in (('ДОХІД', r, d['thr']), ('СТОП', y, 0.0)):
            rows = []; ntest = 0
            for f in F:
                x = F[f]; ok = np.isfinite(x)
                if (ok & disc).sum() < 90 or (ok & conf).sum() < 90:
                    continue
                if f == 'nospot':
                    lo = ok & (x == 0); hi = ok & (x == 1); q1 = q2 = .5
                else:
                    q1, q2 = np.quantile(x[ok & disc], [1 / 3, 2 / 3])
                    if not (q2 > q1):
                        continue
                    lo = ok & (x <= q1); hi = ok & (x >= q2)
                if min((lo & disc).sum(), (hi & disc).sum(), (lo & conf).sum(), (hi & conf).sum()) < 30:
                    continue
                ntest += 1; dd, td = G.tdiff(out[disc], tt[disc], lo[disc], hi[disc]); dc, tc = G.tdiff(out[conf], tt[conf], lo[conf], hi[conf])
                sel = abs(td) >= 2.5 and abs(dd) / 100 >= thr; ok2 = sel and dd * dc > 0 and tc * np.sign(td) >= 2.0 and abs(dc) >= .5 * abs(dd)
                rows.append((abs(td), f, q1, q2, out[lo & disc].mean(), out[hi & disc].mean(), out[lo & conf].mean(), out[hi & conf].mean(), td, tc, sel, ok2))
            rows.sort(reverse=True); S_ = [x for x in rows if x[10]]; print('  %s: ознак перевірено %d, відбір на розкритті пройшли %d, підтверджено %d' % (nm, ntest, len(S_), sum(x[11] for x in S_)))
            for x in (S_ if S_ else rows[:2]):
                print('     %s %-36s третини %.3g / %.3g | НИЗ %+7.2f / %+7.2f | ВЕРХ %+7.2f / %+7.2f | t %+.1f / %+.1f%s' % (
                    '•' if x[10] else '·', NFN[x[1]][:36], x[2], x[3], x[4] * 100, x[6] * 100, x[5] * 100, x[7] * 100, x[8], x[9], '  ← ПІДТВЕРДЖЕНО' if x[11] else ('' if x[10] else '  (найближче)')))
            OUT[(lab, nm)] = [(x[1], x[2], x[3], x[8], x[9], x[10], x[11]) for x in rows]
    pickle.dump(dict(R=R, OUT=OUT), open('/tmp/ws3/%s_aud.pkl' % SET, 'wb'))
