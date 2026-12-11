"""DSH (HYPOTHESES.md 11.12.2026): розмивання як окремий шорт. ST_SUP=cg3 python3 research/dsh_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, dx_run as DX

DEFS = (('A ріст за 90 діб >= 10.9%', 90, .109), ('B стрибок за 7 діб >= 5%', 7, .05), ('C ріст за 30 діб >= 10%', 30, .10)); HOLDS = (168, 336, 720)


def tclu(v, t):
    q = pd.DataFrame({'v': v - v.mean(), 'g': t // 168}).groupby('g').v.sum().values
    return v.mean() / max(np.sqrt((q ** 2).sum()) / len(v), 1e-12)


def main():
    SUP = S.supply_hist(); names = S.all_names(); acc = {h: [] for h in HOLDS}; ev = []
    for s in names:
        df = S.load_st(s); df = df.loc[:df.c.last_valid_index()]; h, l, c = (df[x].values.astype(float) for x in ('h', 'l', 'c')); n = len(c); g = df.index.values; t0 = int(g[0]); F = {}
        for hd in HOLDS:
            f = np.full(n, np.nan)
            if n > hd:
                f[:n - hd] = c[hd:] / c[:n - hd] - 1
            F[hd] = f; ok = np.isfinite(f); acc[hd].append(pd.Series(f[ok].astype(np.float32), index=g[ok])[::6])
        sup = SUP.get(s)
        if sup is None or len(sup) < 60:
            continue
        sv = sup.reindex(range(int(sup.index.min()), int(sup.index.max()) + 1)).ffill(limit=5); P = np.cumsum(np.nan_to_num(df.fr.values))
        for lab, k, thr in DEFS:
            gr = (sv / sv.shift(k) - 1).shift(1)                     # на початок дня D відомо значення дня D−1
            ab = (gr >= thr).values; d = gr.index.values; last = -10 ** 9
            below = pd.Series((gr < thr).values.astype(float)).rolling(30).sum().shift(1).values   # 30 діб поспіль нижче порогу
            for j in np.nonzero(ab)[0]:
                if not (below[j] >= 30) or d[j] - last < 30:
                    continue
                i = int(d[j]) * 24 - t0
                if i < 24 or i >= n - 2 or not (c[i] > 0):
                    continue
                last = d[j]; rec = {'k': lab, 's': s, 't': int(d[j]) * 24, 'gr': gr.values[j]}
                for hd in HOLDS:
                    rec['r%d' % hd] = DX.dyn(h, l, c, P, i, -1, .5, 9., hd, 0, 0, 0, S.COST, S.SLIP, False)[0]; rec['f%d' % hd] = F[hd][i]
                ev.append(rec)
    E = pd.DataFrame(ev); M = {hd: pd.concat(acc[hd]).groupby(level=0).mean() for hd in HOLDS}
    for hd in HOLDS:
        m = M[hd].reindex(range(int(M[hd].index.min()), int(M[hd].index.max()) + 1)).interpolate(limit=6); E['x%d' % hd] = -(E['f%d' % hd] - m.reindex(E.t.values).values)
    te = E.t >= S.T_L; passed = []
    for lab, k, thr in DEFS:
        g = E[E.k == lab]; a = g[~te.loc[g.index]]; b = g[te.loc[g.index]]; okh = []
        print('\n%s: подій %d (навчання %d, останній рік %d), монет %d; медіана росту в момент події +%.1f%%' % (lab, len(g), len(a), len(b), g.s.nunique(), g.gr.median() * 100))
        for hd in HOLDS:
            x = g['x%d' % hd].dropna(); t = tclu(x.values, g.loc[x.index].t.values) if len(x) > 10 else np.nan; xa = a['x%d' % hd].mean(); xb = b['x%d' % hd].mean(); ra = a['r%d' % hd].mean(); rb = b['r%d' % hd].mean()
            ok = bool(a['x%d' % hd].notna().sum() >= 100 and b['x%d' % hd].notna().sum() >= 100 and xa >= .02 and xb >= .02 and t >= 3 and ra > 0 and rb > 0); okh.append(ok)
            print('   %2d діб: надлишок шорту %+6.2f%% / %+6.2f%% (t %+.1f) | угода після витрат %+6.2f%% / %+6.2f%% | плюсових %2.0f%% / %2.0f%% | n %d / %d%s' % (
                hd // 24, xa * 100, xb * 100, t, ra * 100, rb * 100, (a['r%d' % hd] > 0).mean() * 100, (b['r%d' % hd] > 0).mean() * 100, a['r%d' % hd].notna().sum(), b['r%d' % hd].notna().sum(), '  ← умова виконана' if ok else ''))
        if any(okh[i] and okh[i + 1] for i in range(len(okh) - 1)):
            passed.append(lab)
    print('\nЗараховано (два сусідні строки):', passed or 'нічого')
    for hd in HOLDS:
        allr = -(pd.concat(acc[hd])); print('контроль «шорт будь-чого» на %2d діб, сирий рух (без витрат): навчання %+.2f%%, останній рік %+.2f%%' % (hd // 24, allr[allr.index < S.T_L].mean() * 100, allr[allr.index >= S.T_L].mean() * 100))
    E.to_pickle('/tmp/ws3/dsh_ev.pkl')


if __name__ == '__main__':
    assert S.CG3; main()
