"""AUD-4 (HYPOTHESES.md 11.12.2026): стійкість паперових правил CR, PS, LF — сусідні пороги, подвійні витрати, півріччя, без 5 найкращих монет.
ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/aud4_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, ws2_search as W

RULES = {'CR шорт': dict(side=-1, ex=(.5, .5, 720), conds=[('crowd', 1, 2.873, (2.5, 3.3)), ('loi', 1, 7.1004, (6.95, 7.25))]),
         'PS шорт': dict(side=-1, ex=(.5, .15, 336), conds=[('dtop24', 1, .2069, (.17, .25)), ('snet24', -1, -.04195, (-.03, -.055)), ('npump90', 1, 3, (2, 4))]),
         'LF лонг': dict(side=1, ex=(.5, 1., 720), conds=[('loi', -1, 6.5383, (6.4, 6.7)), ('lcap', -1, 8.01, (7.85, 8.2)), ('fsum168', 1, .287, (.25, .33))])}

if __name__ == '__main__':
    assert S.CG3
    X, OL, OS, ci, t = W.load(); names = np.array(S.all_names())

    def mask(conds, repl=None):
        m = np.ones(len(t), bool)
        for k, (f, sg, th, _) in enumerate(conds):
            th = repl[1] if repl and repl[0] == k else th; x = X[f]
            m &= (np.nan_to_num(x, nan=-np.inf) >= th) if sg > 0 else (np.nan_to_num(x, nan=np.inf) <= th)
        return m

    for lab, R in RULES.items():
        O = OL if R['side'] > 0 else OS; e = S.exit_index(R['side'], *R['ex'])

        def tr(m):
            idx = S.dedup_rows(ci, t, np.flatnonzero(m & np.isfinite(O[:, e])), 168); return idx, O[idx, e].astype(float)

        idx, r = tr(mask(R['conds'])); tt = t[idx]; te = tt >= S.T_L; print('\n=== %s: угод %d / %d, на угоду %+.2f%% / %+.2f%%, стопів %.0f%% / %.0f%%' % (lab, (~te).sum(), te.sum(), r[~te].mean() * 100, r[te].mean() * 100, (r[~te] <= -.45).mean() * 100, (r[te] <= -.45).mean() * 100)); okn = True
        for k, (f, sg, th, alts) in enumerate(R['conds']):
            out = '   поріг «%s» %s %.4g:' % (S.FN.get(f, f)[:30], '>=' if sg > 0 else '<=', th)
            for a in alts:
                i2, r2 = tr(mask(R['conds'], (k, a))); t2 = t[i2] >= S.T_L; out += '  %.4g → %+5.2f%% / %+5.2f%% (n %d / %d)' % (a, r2[~t2].mean() * 100, r2[t2].mean() * 100, (~t2).sum(), t2.sum()); okn &= bool(r2[~t2].mean() > 0 and r2[t2].mean() > 0)
            print(out)
        r2 = r - .0025 - .003 * (r <= -.45); okc = bool(r2[~te].mean() > 0 and r2[te].mean() > 0); print('   подвійні витрати: %+.2f%% / %+.2f%%' % (r2[~te].mean() * 100, r2[te].mean() * 100))
        dt = pd.to_datetime(tt * 3600, unit='s'); hy = np.array(['%d-%d' % (x.year, 1 if x.month <= 6 else 2) for x in dt]); hs = [(h, r[hy == h].mean() * 100, (hy == h).sum()) for h in sorted(set(hy))]; full = [x for x in hs if x[0] >= '2024-1']
        okh = sum(x[1] > 0 for x in full) >= 4; print('   по піврічях: ' + ' | '.join('%s: %+.1f%% (%d)' % x for x in hs) + '  → плюсових %d із %d' % (sum(x[1] > 0 for x in full), len(full)))
        sm = pd.Series(r).groupby(names[ci[idx]]).sum().sort_values(ascending=False); top = set(sm.index[:5]); keep = ~np.isin(names[ci[idx]], list(top)); okt = bool(r[keep].mean() > 0)
        print('   без 5 найкращих монет (%s): %+.2f%% на угоду (їхня частка в сумі %.0f%%); монет усього %d' % (', '.join(x[:-4] for x in sm.index[:5]), r[keep].mean() * 100, sm.iloc[:5].sum() / r.sum() * 100, len(sm)))
        print('   → %s (сусідні пороги %s, подвійні витрати %s, півріччя %s, без 5 монет %s)' % ('РЕАЛЬНИЙ КАНДИДАТ' if okn and okc and okh and okt else 'НЕ проходить', *('так' if x else 'ні' for x in (okn, okc, okh, okt))))
