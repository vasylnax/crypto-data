"""GLUE (HYPOTHESES.md 12.12.2026): одна модель з усіх ознак — LightGBM на результат угоди; навчання до 01.04.2025, перевірка 05–09.2025, тест з 01.11.2025 один раз.
ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/glue_run.py"""
import os, sys, pickle, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd, lightgbm as lgb
import st_lib as S, ws2_search as W, rob_run as RB

H = lambda y, m, d=1: int(pd.Timestamp(y, m, d).timestamp() // 3600)
T_TR, V0, V1, T_TE = H(2025, 4), H(2025, 5), H(2025, 10), S.T_L
PAR = dict(objective='regression', learning_rate=0.03, num_leaves=31, min_data_in_leaf=2000, feature_fraction=0.5, bagging_fraction=0.5, bagging_freq=1, lambda_l2=10.0, max_bin=63, num_threads=2, seed=1, verbose=-1)

if __name__ == '__main__':
    X, OL, OS, ci, t = W.load(); names = S.all_names(); cols = list(S.FEAT); F = [X[k] for k in cols]; grp = ['база'] * len(cols)
    for f in ('nf', 'nf2', 'at', 'cz'):
        z = np.load('/tmp/ws3/%s.npz' % f)
        for k in z.files:
            cols.append(f + '_' + k); F.append(z[k]); grp.append(f)
    F = np.column_stack(F).astype(np.float32); del X; print('ознак %d, рядків %d' % (F.shape[1], len(F)), flush=True)
    C = RB.cands(); six = {s: i for i, s in enumerate(names)}; C = C.assign(c=C.s.map(six))
    out = {}
    for side, lab, y, bar, rules in ((1, 'ЛОНГ (стоп 50 / тейк 100 / 30 діб)', OL[:, S.exit_index(1, .5, 1.0, 720)], 5.0, ('L1', 'LF')), (-1, 'ШОРТ (стоп 50 / тейк 15 / 30 діб)', OS[:, S.exit_index(-1, .5, .15, 720)], 2.3, ('v2', 'PS', 'CR'))):
        y = y.astype(np.float32); ok = np.isfinite(y); tr = ok & (t < T_TR); va = ok & (t >= V0) & (t < V1); te = ok & (t >= T_TE)
        yt = y.copy()                                         # GLUE-2: ціль навчання — результат мінус середній по всіх монетах у ту саму мить
        if os.environ.get('GLUE_XS') == '1':
            g = pd.DataFrame({'t': t[ok], 'y': y[ok]}).groupby('t').y.transform('mean').values; yt[ok] = y[ok] - g
        ex = {}                                              # кандидати наявних правил: монета → відсортовані години
        for c, g in C[C.k.isin(rules)].groupby('c'):
            ex[int(c)] = np.sort(g.t.values)
        print('\n=== %s === навчання %d рядків, перевірка %d, тест %d; середній результат усіх рядків: %+.2f%% / %+.2f%% / %+.2f%%' % (lab, tr.sum(), va.sum(), te.sum(), y[tr].mean() * 100, y[va].mean() * 100, y[te].mean() * 100), flush=True)
        for var, use in (('усі 117 ознак', np.ones(len(cols), bool)), ('без стрічки угод (AT)', np.array([g != 'at' for g in grp]))):
            fc = [c for c, u in zip(cols, use) if u]; dtr = lgb.Dataset(F[tr][:, use], yt[tr], feature_name=fc, free_raw_data=True); dva = lgb.Dataset(F[va][:, use], yt[va], reference=dtr)
            m = lgb.train(PAR, dtr, 600, valid_sets=[dva], callbacks=[lgb.early_stopping(50, verbose=False)]); sv = m.predict(F[va][:, use]); iT = np.flatnonzero(te); st = m.predict(F[iT][:, use])
            imp = pd.Series(m.feature_importance('gain'), index=fc).sort_values(ascending=False); print('--- %s: дерев %d; найважливіші: %s' % (var, m.best_iteration, ', '.join('%s %.0f%%' % (k, v / imp.sum() * 100) for k, v in imp.head(8).items())), flush=True)
            for q in (0.005, 0.02, 0.001):
                thr = np.quantile(sv, 1 - q); idx = S.dedup_rows(ci, t, iT[st >= thr], 168); v = y[idx].astype(float); tt = t[idx]
                if len(idx) < 5:
                    print('   найкращі %.1f%%: угод %d' % (q * 100, len(idx))); continue
                mid = (T_TE + t[te].max()) // 2; new = np.array([not (int(c) in ex and np.any(np.abs(ex[int(c)] - h) <= 168)) for c, h in zip(ci[idx], tt)])
                op = []; usd = 0.0; nt = 0
                for h, r in sorted(zip(tt, v)):                               # описово: 8 місць по $750, місце зайняте всі 30 діб
                    op = [e for e in op if e > h]
                    if len(op) < 8:
                        op.append(h + 720); usd += r * 750; nt += 1
                print('   найкращі %.1f%%%s: угод %d на %d монетах | на угоду %+.2f%% (t %.1f) | півроку %+.2f%% / %+.2f%% | у плюсі %.0f%% | нових щодо %s: %d угод, %+.2f%% (t %.1f) | 8 місць по $750: %d угод, $%+.0f' % (q * 100, ' [основний]' if q == 0.005 else '', len(idx), len(set(ci[idx])), v.mean() * 100, S.tweek(v, tt), v[tt < mid].mean() * 100 if (tt < mid).any() else 0, v[tt >= mid].mean() * 100 if (tt >= mid).any() else 0,
                      (v > 0).mean() * 100, '/'.join(rules), new.sum(), v[new].mean() * 100 if new.any() else 0, S.tweek(v[new], tt[new]) if new.sum() > 5 else 0, nt, usd), flush=True)
                out[(side, var, q)] = dict(idx=idx, v=v, new=new)
    pickle.dump(out, open('/tmp/ws3/glue%s.pkl' % ('2' if os.environ.get('GLUE_XS') == '1' else ''), 'wb'))
