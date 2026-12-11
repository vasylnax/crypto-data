"""PSS (HYPOTHESES.md 11.12.2026): стопи шорту PS — які угоди вибиває і чи видно це наперед. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/pss_run.py"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
import st_lib as S, ws2_search as W, n3_stats as N


def main():
    X, O, ci, t, yr, tr, te, tix, base = W.prep(); full = tr | te; names = S.all_names()
    ge = lambda f, th: np.nan_to_num(X[f], nan=-np.inf) >= th; le = lambda f, th: np.nan_to_num(X[f], nan=np.inf) <= th
    idx = S.dedup_rows(ci, t, np.flatnonzero(full & ge('dtop24', 0.2069) & le('snet24', -0.04195) & ge('npump90', 3)), 168); e = S.exit_index(-1, 0.5, 0.15, 336)
    v = O[-1][idx, e].astype(float); y = yr[idx]; tt = t[idx]; a = y < 2; b = y == 2; st = v <= -0.45
    print('PS: %d угод, стопів %d (%.1f%%): навчання %d із %d (%.1f%%), останній рік %d із %d (%.1f%%). Без стопів середнє було б %+.2f%%; стопи забирають %.1f в.п. на угоду'
          % (len(v), st.sum(), st.mean() * 100, (st & a).sum(), a.sum(), st[a].mean() * 100, (st & b).sum(), b.sum(), st[b].mean() * 100, v[~st].mean() * 100, (v[~st].mean() - v.mean()) * 100))
    C = []
    for f in S.FEAT:
        z = X[f][idx].astype(float); za = z[a & np.isfinite(z)]
        if len(za) < 400:
            continue
        for q, op in ((0.2, '<='), (0.25, '<='), (0.33, '<='), (0.8, '>='), (0.75, '>='), (0.67, '>=')):
            th = float(np.quantile(za, q)); k = ((z <= th) if op == '<=' else (z >= th)) & np.isfinite(z); ka = k & a; ra = ~k & a
            if ka.sum() < 50 or (st & ra).sum() == 0:
                continue
            cap = (st & ka).sum() / max((st & a).sum(), 1); lift = st[ka].mean() / st[ra].mean()
            C.append(dict(f=f, op=op, th=th, k=k, share=ka.mean() / a.mean() if a.mean() else 0, n=int(ka.sum()), cap=cap, lift=lift, ok=bool(cap >= 0.4 and lift >= 2)))
    A = pd.DataFrame(C); print('умов перевірено: %d; пройшли відбір на навчанні: %d' % (len(A), A.ok.sum())); sel = []
    for r in A[A.ok].sort_values('lift', ascending=False).itertuples():
        if r.f not in [s.f for s in sel]:
            sel.append(r)
        if len(sel) >= 5:
            break
    print('\nНавчання — де стопів найбільше (12 ознак із найбільшим відношенням):'); seen = set()
    for r in A.sort_values('lift', ascending=False).itertuples():
        if r.f in seen or r.n < 150:
            continue
        seen.add(r.f); ka = r.k & a; print('  %-48s %s %-9.4g у хвості %3d угод (%2.0f%%), стопів %2d (%.0f%% усіх стопів), частка стопів %4.1f%% проти %4.1f%% у решті (×%.1f) %s'
                                           % (S.FN[r.f], r.op, r.th, r.n, r.n / a.sum() * 100, (st & ka).sum(), r.cap * 100, st[ka].mean() * 100, st[~r.k & a].mean() * 100, r.lift, '← відбір' if r.ok else ''))
        if len(seen) >= 12:
            break
    print('\nПЕРЕВІРКА відібраних (останній рік, база %+.2f%% на угоду, стопів %.1f%%):' % (v[b].mean() * 100, st[b].mean() * 100) if sel else '\nВідбір на навчанні не пройшла жодна умова.')
    for r in sel:
        kb = r.k & b; rb = ~r.k & b; lift = st[kb].mean() / st[rb].mean() if st[rb].mean() > 0 else float('inf'); ok = lift >= 1.5 and v[rb].mean() > v[b].mean()
        print('  %-48s %s %-9.4g у хвості %3d угод (%2.0f%%): стопів %4.1f%% проти %4.1f%% у решті (×%.1f); хвіст %+.2f%% на угоду, решта %+.2f%% → %s'
              % (S.FN[r.f], r.op, r.th, kb.sum(), kb.sum() / b.sum() * 100, st[kb].mean() * 100, st[rb].mean() * 100, lift, v[kb].mean() * 100, v[rb].mean() * 100, 'ЗАРАХОВАНО' if ok else 'ні'))
    print('\n== Описово: частка стопів і результат по третинах (усі три роки) ==')
    for f in ('om', 'lcap', 'loi', 'lqv', 'oiturn', 'crowd', 'toppos', 'lr', 'f', 'fsum168', 'vol168', 'from_lo90', 'r168', 'maxpump90', 'npump90', 'age'):
        z = X[f][idx].astype(float); m = np.isfinite(z); q = np.quantile(z[m], [1 / 3, 2 / 3])
        print('  %-46s ' % S.FN[f] + ' | '.join('%s: стопів %4.1f%%, %+5.1f%%' % (lab, st[k].mean() * 100, v[k].mean() * 100) for lab, k in (('низ (<= %.3g)' % q[0], m & (z <= q[0])), ('середина', m & (z > q[0]) & (z < q[1])), ('верх (>= %.3g)' % q[1], m & (z >= q[1]))))
              + (' | немає даних: %d угод, стопів %.1f%%' % ((~m).sum(), st[~m].mean() * 100) if (~m).sum() > 20 else ''))
    l1 = (np.nan_to_num(X['om'][idx]) >= 0.2) & (np.nan_to_num(X['from_lo90'][idx], nan=-9) >= 0.865) & (np.nan_to_num(X['maxpump90'][idx], nan=9e9) <= 0.895)
    print('  монета в той момент проходила умови L1 (OI/кап >= 0.2, від дна >= +86%%, без пампу): %d угод, стопів %.1f%%, %+.1f%% на угоду; решта: стопів %.1f%%, %+.1f%%' % (l1.sum(), st[l1].mean() * 100 if l1.any() else 0, v[l1].mean() * 100 if l1.any() else 0, st[~l1].mean() * 100, v[~l1].mean() * 100))
    hi = np.nan_to_num(X['om'][idx]) >= 0.4; print('  OI/кап >= 0.40 (як сигнал L1 зараз): %d угод, стопів %.1f%%, %+.1f%% на угоду' % (hi.sum(), st[hi].mean() * 100 if hi.any() else 0, v[hi].mean() * 100 if hi.any() else 0))
    D = []
    for c_, g in pd.DataFrame({'ci': ci[idx][st], 't': tt[st]}).groupby('ci'):
        df = S.load_st(names[c_]); df = df.loc[:df.c.last_valid_index()]; t0 = int(df.index[0]); h, l, c = (df[q].values.astype(np.float64) for q in ('h', 'l', 'c'))
        for t_ in g.t.values:
            k, d = N.kind_one(h, l, c, int(t_) - t0, -1, 0.5, 0.15, 336); i = int(t_) - t0; D.append((names[c_][:-4], pd.Timestamp(int(t_) * 3600, unit='s').strftime('%Y-%m-%d'), d, np.nanmax(h[i + 1:i + 337]) / c[i] - 1))
    D = pd.DataFrame(D, columns=['s', 'd', 'h', 'mx']); print('\n  стопи: до стопа минає медіана %.0f год (чверть — за %.0f год, три чверті — за %.0f год); максимум ціни за 14 діб після входу: медіана +%.0f%%, найбільший +%.0f%%'
                                                               % (D.h.median(), D.h.quantile(0.25), D.h.quantile(0.75), D.mx.median() * 100, D.mx.max() * 100))
    cnt = D.s.value_counts(); print('  монети зі стопами (%d різних): ' % len(cnt) + ', '.join('%s×%d' % (s, n) if n > 1 else s for s, n in cnt.items()))
    mon = pd.Series(1, index=pd.to_datetime(tt[st] * 3600, unit='s').strftime('%Y-%m')).groupby(level=0).sum(); print('  стопи по місяцях входу: ' + ' '.join('%s:%d' % (k[2:], n) for k, n in mon.items()))


if __name__ == '__main__':
    main()
