"""L1P (HYPOTHESES.md 11.12.2026): L1 одразу після пампу останнього тижня. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/l1p_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, l1a_run as A, cgx_run as G

if __name__ == '__main__':
    assert S.CG3
    H = A.load(); E = A.ev_bot(H, A.mask(H, om=0.4)); E = E[np.isfinite(E.o1.values)].copy(); names = S.all_names(); F = {k: np.full(len(E), np.nan) for k in ('r168', 'mp7', 'lo90')}; pos = {(c, t): k for k, (c, t) in enumerate(zip(E.ci.values, E.t.values))}
    for ci, g in E.groupby('ci'):
        df = S.load_st(names[ci]); c = df.c.values.astype(float); l = df.l.values.astype(float); t0 = int(df.index[0])
        for t in g.t.values:
            i = int(t) - t0; k = pos[(ci, t)]
            if i < 240:
                continue
            F['r168'][k] = c[i] / c[i - 168] - 1 if c[i - 168] > 0 else np.nan
            w = [c[j] / c[j - 72] - 1 for j in range(i - 167, i + 1) if c[j - 72] > 0]; F['mp7'][k] = max(w) if w else np.nan
            lo = np.nanmin(l[max(0, i - 2159):i + 1]); F['lo90'][k] = c[i] / lo - 1 if lo > 0 else np.nan
    r = E.o1.values; t = E.t.values; te = t >= S.T_L; print('угод L1 (0.40): %d (навчання %d, останній рік %d); у середньому %+.2f%% / %+.2f%%' % (len(E), (~te).sum(), te.sum(), r[~te].mean() * 100, r[te].mean() * 100))
    print('розподіл: ціна за 7 діб — медіана %+.0f%%, 75-й %+.0f%%, 90-й %+.0f%% | ріст за 72 год у межах тижня — медіана %+.0f%%, 90-й %+.0f%% | над мінімумом 90 діб — медіана %+.0f%%, 90-й %+.0f%%' % (
        np.nanmedian(F['r168']) * 100, np.nanquantile(F['r168'], .75) * 100, np.nanquantile(F['r168'], .9) * 100, np.nanmedian(F['mp7']) * 100, np.nanquantile(F['mp7'], .9) * 100, np.nanmedian(F['lo90']) * 100, np.nanquantile(F['lo90'], .9) * 100))
    for lab, f, th in (('ціна за 7 діб >= +100%', 'r168', 1.0), ('ріст за 72 год у межах тижня >= +89.5%', 'mp7', .895), ('над мінімумом 90 діб >= +200%', 'lo90', 2.0), ('довідково: ціна за 7 діб >= +50%', 'r168', .5), ('довідково: ціна за 7 діб >= +150%', 'r168', 1.5)):
        x = F[f]; ok = np.isfinite(x); b = ok & (x >= th); a = ok & (x < th); dd, tt = G.tdiff(r, t, a, b); d1 = r[b & ~te].mean() - r[a & ~te].mean(); d2 = r[b & te].mean() - r[a & te].mean()
        enough = min((a & ~te).sum(), (b & ~te).sum(), (a & te).sum(), (b & te).sum()) >= 30; hit = enough and d1 * d2 > 0 and abs(tt) >= 3 and not lab.startswith('довідково')
        st = lambda m: '%2.0f%% / %2.0f%%' % ((r[m] <= -.29).mean() * 100, (r[m] >= .95).mean() * 100)
        print('%-42s ТАК: %+6.2f / %+6.2f%% (n %3d / %3d; стоп / тейк %s) | НІ: %+6.2f / %+6.2f%% (n %3d / %3d; %s) | різниця %+6.2f / %+6.2f пп, t %+.1f%s%s' % (
            lab, r[b & ~te].mean() * 100, r[b & te].mean() * 100, (b & ~te).sum(), (b & te).sum(), st(b), r[a & ~te].mean() * 100, r[a & te].mean() * 100, (a & ~te).sum(), (a & te).sum(), st(a), d1 * 100, d2 * 100, tt, '' if enough else '  (мало угод)', '  ← ЗАРАХОВАНО' if hit else ''))
    pd.DataFrame(dict(F, r=r, t=t)).to_pickle('/tmp/ws3/l1p.pkl')
