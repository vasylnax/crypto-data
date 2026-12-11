"""PSF (HYPOTHESES.md 11.12.2026): фільтри для шорту PS. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/psf_run.py"""
import math, os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
import st_lib as S, ws2_search as W, ws2_deep as Dp


def welch(a, b):
    return (a.mean() - b.mean()) / math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b)) if len(a) > 5 and len(b) > 5 else 0.0


def main():
    X, O, ci, t, yr, tr, te, tix, base = W.prep(); full = tr | te; names = S.all_names()
    ge = lambda f, th: np.nan_to_num(X[f], nan=-np.inf) >= th; le = lambda f, th: np.nan_to_num(X[f], nan=np.inf) <= th
    idx = S.dedup_rows(ci, t, np.flatnonzero(full & ge('dtop24', 0.2069) & le('snet24', -0.04195) & ge('npump90', 3)), 168); e = S.exit_index(-1, 0.5, 0.15, 336)
    v = O[-1][idx, e].astype(float); bm = base[-1][tix[idx], e].astype(float); x = v - bm; y = yr[idx]; tt = t[idx]; a = y < 2; b = y == 2; tmid = int(np.median(np.unique(t[te]))); h1 = b & (tt < tmid); h2 = b & (tt >= tmid)
    print('PS: %d угод (навчання %d, останній рік %d). База: навчання %+.2f%% (надлишок %+.2f), останній рік %+.2f%% (надлишок %+.2f)' % (len(idx), a.sum(), b.sum(), v[a].mean() * 100, x[a].mean() * 100, v[b].mean() * 100, x[b].mean() * 100))
    C = []
    for f in S.FEAT:
        z = X[f][idx].astype(float); za = z[a & np.isfinite(z)]
        if len(za) < 400:
            continue
        for q, op in ((0.5, '<='), (0.67, '<='), (0.8, '<='), (0.2, '>='), (0.33, '>='), (0.5, '>=')):
            th = float(np.quantile(za, q)); k = (np.nan_to_num(z, nan=np.inf) <= th) if op == '<=' else (np.nan_to_num(z, nan=-np.inf) >= th)
            ka = k & a; da = ~k & a
            if ka.sum() < 300 or da.sum() < 30:
                continue
            tw = welch(x[ka], x[da]); d = x[ka].mean() - x[da].mean(); yok = all(x[ka & (y == yy)].mean() > x[a & (y == yy)].mean() for yy in (0, 1) if (ka & (y == yy)).sum() > 10)
            C.append(dict(f=f, op=op, th=th, k=k, n=int(ka.sum()), d=d, t=tw, ok=bool(d >= 0.02 and tw >= 2.5 and yok), mk=v[ka].mean(), xk=x[ka].mean(), md=v[da].mean()))
    A = pd.DataFrame(C); print('умов перевірено: %d; пройшли відбір на навчанні: %d' % (len(A), A.ok.sum()))
    sel = []
    for r in A[A.ok].sort_values('t', ascending=False).itertuples():
        if r.f not in [s.f for s in sel]:
            sel.append(r)
        if len(sel) >= 5:
            break
    print('\nНайсильніші на навчанні (довідка, 12 за t, з різних ознак):'); seen = set()
    for r in A.sort_values('t', ascending=False).itertuples():
        if r.f in seen:
            continue
        seen.add(r.f); print('  %-48s %s %-9.4g залишено %4d: %+5.1f%% (надл. %+5.1f) | відкинуто %+5.1f%% | різниця надлишку %+5.1f в.п., t %.1f %s' % (S.FN[r.f], r.op, r.th, r.n, r.mk * 100, r.xk * 100, r.md * 100, r.d * 100, r.t, '← відбір' if r.ok else ''))
        if len(seen) >= 12:
            break
    print('\nПЕРЕВІРКА відібраних (останній рік):' if sel else '\nВідбір на навчанні не пройшла жодна умова — перевірку для фільтрів не відкриваю.')
    for r in sel:
        kb = r.k & b; ok = (v[kb].mean() >= v[b].mean() + 0.015 and x[kb].mean() >= x[b].mean() + 0.01 and x[r.k & h1].mean() > x[h1].mean() and x[r.k & h2].mean() > x[h2].mean())
        print('  %-48s %s %-9.4g залишено %3d із %d: %+5.2f%% на угоду (база %+.2f), надлишок %+5.2f (база %+.2f), половини надлишку %+.1f / %+.1f (база %+.1f / %+.1f), відкинуті %+.2f%% → %s'
              % (S.FN[r.f], r.op, r.th, kb.sum(), b.sum(), v[kb].mean() * 100, v[b].mean() * 100, x[kb].mean() * 100, x[b].mean() * 100, x[r.k & h1].mean() * 100, x[r.k & h2].mean() * 100, x[h1].mean() * 100, x[h2].mean() * 100,
                 v[~r.k & b].mean() * 100, 'ЗАРАХОВАНО' if ok else 'ні'))
    print('\n== Описово ==')
    q = np.quantile(bm, [1 / 3, 2 / 3])
    for lab, m in (('альти падали (шорт будь-чого >= %+.1f%%)' % (q[1] * 100), bm >= q[1]), ('ринок рівний', (bm > q[0]) & (bm < q[1])), ('альти росли (шорт будь-чого <= %+.1f%%)' % (q[0] * 100), bm <= q[0])):
        print('  %-46s %4d угод: PS %+6.2f%% на угоду, плюсових %2.0f%%, «шорт будь-чого» %+6.2f%%, надлишок %+5.2f в.п. | навчання %+.1f%% / останній рік %+.1f%%'
              % (lab, m.sum(), v[m].mean() * 100, (v[m] > 0).mean() * 100, bm[m].mean() * 100, x[m].mean() * 100, v[m & a].mean() * 100, v[m & b].mean() * 100))
    hh = np.searchsorted(Dp.HB, tt, side='right'); print('  по піврічях (угод, на угоду, надлишок): ' + ' | '.join('%s: %d, %+.1f%%, %+.1f' % (Dp.HN[k], (hh == k).sum(), v[hh == k].mean() * 100, x[hh == k].mean() * 100) for k in range(6)))
    wk = pd.Series(1, index=tt // 168).groupby(level=0).sum(); print('  сигналів на тиждень: медіана %.0f, 90%% тижнів <= %.0f, максимум %d; тижнів без сигналу %.0f%%' % (wk.median(), wk.quantile(0.9), wk.max(), (1 - len(wk) / ((tt.max() - tt.min()) / 168 + 1)) * 100))
    # стакан: архів bookDepth (лише останній рік)
    rows = []
    for c_, g in pd.DataFrame({'ci': ci[idx], 't': tt, 'k': np.arange(len(idx))}).groupby('ci'):
        fn = '/tmp/bd_local/%s.npz' % names[c_]
        if not os.path.exists(fn):
            continue
        z = np.load(fn); Bd = pd.DataFrame(z['d'].astype(float), index=z['t'], columns=['b5', 'b4', 'b3', 'b2', 'b1', 'b02', 'a02', 'a1', 'a2', 'a3', 'a4', 'a5']); Bd = Bd[~Bd.index.duplicated()]
        for t_, k in zip(g.t.values, g.k.values):
            if t_ in Bd.index and Bd.at[t_, 'b2'] > 0:
                rows.append((k, Bd.at[t_, 'a2'] / Bd.at[t_, 'b2'], Bd.at[t_, 'a5'] / Bd.at[t_, 'b5'] if Bd.at[t_, 'b5'] > 0 else np.nan))
    if rows:
        Bk = pd.DataFrame(rows, columns=['k', 'imb2', 'imb5']); Bk['v'] = v[Bk.k.values]; Bk['x'] = x[Bk.k.values]
        for col, nm in (('imb2', 'стакан: продавці / покупці в межах 2%'), ('imb5', 'стакан: продавці / покупці в межах 5%')):
            z = Bk.dropna(subset=[col]); qq = z[col].quantile([1 / 3, 2 / 3]).values
            print('  %s (%d угод зі стаканом): ' % (nm, len(z)) + ' | '.join('%s: %d, %+.1f%% (надл. %+.1f)' % (lab, m.sum(), z.v[m].mean() * 100, z.x[m].mean() * 100) for lab, m in (('покупців більше (<= %.2f)' % qq[0], z[col] <= qq[0]), ('порівну', (z[col] > qq[0]) & (z[col] < qq[1])), ('продавців більше (>= %.2f)' % qq[1], z[col] >= qq[1]))))


if __name__ == '__main__':
    main()
