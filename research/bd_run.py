"""BD (HYPOTHESES.md 11.12.2026): великий обвал за раз → лонг на відскок (не після пампу). ST_SUP=cg3 python3 research/bd_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, dx_run as DX

DEFS = (('A за 1 год <= −15%', 1, -.15), ('B за 4 год <= −20%', 4, -.20), ('C за 24 год <= −30%', 24, -.30)); HZ = (4, 24, 72); TRD = (('t24', .15, .15, 24), ('t72', .20, .30, 72))


def tclu(v, t):
    q = pd.DataFrame({'v': v - v.mean(), 'g': t // 168}).groupby('g').v.sum().values
    return v.mean() / max(np.sqrt((q ** 2).sum()) / len(v), 1e-12)


def main():
    names = S.all_names(); acc = {h: [] for h in HZ}; a24 = []; ev = []
    for s in names:
        df = S.load_st(s); df = df.loc[:df.c.last_valid_index()]; h, l, c = (df[x].values.astype(float) for x in ('h', 'l', 'c')); oi = df.oi.values.astype(float); n = len(c); g = df.index.values
        if n < 400:
            continue
        F = {}
        for hz in HZ:
            f = np.full(n, np.nan); f[:n - hz] = c[hz:] / c[:n - hz] - 1; F[hz] = f; ok = np.isfinite(f); acc[hz].append(pd.Series(f[ok].astype(np.float32), index=g[ok]))
        b = np.full(n, np.nan); b[24:] = c[24:] / c[:-24] - 1; ok = np.isfinite(b); a24.append(pd.Series(b[ok].astype(np.float32), index=g[ok]))
        P = np.cumsum(np.nan_to_num(df.fr.values)); qv = pd.Series(df.qv.values).rolling(24).sum().values
        for lab, k, thr in DEFS:
            r = np.full(n, np.nan); r[k:] = c[k:] / c[:-k] - 1; last = -10 ** 9
            for i in np.flatnonzero(r <= thr):
                j = i - k                                              # початок вікна обвалу
                if i - last < 72 or j < 170 or i >= n - 2 or not (qv[j] >= 3e6):
                    continue
                last = i; p72 = c[j] / c[j - 72] - 1; p168 = c[j] / c[j - 168] - 1
                if not (np.isfinite(p72) and np.isfinite(p168)):
                    continue
                rec = {'k': lab, 's': s, 't': int(g[i]), 'drop': r[i], 'pump': bool(p72 > .20 or p168 > .30), 'doi': oi[i] / oi[j] - 1 if oi[j] > 0 and oi[i] > 0 else np.nan}
                for hz in HZ:
                    rec['f%d' % hz] = F[hz][i]
                for nm, st, tp, hd in TRD:
                    rec[nm] = DX.dyn(h, l, c, P, i, 1, st, tp, hd, 0, 0, 0, S.COST, S.SLIP, True)[0]
                ev.append(rec)
    E = pd.DataFrame(ev); MK = {hz: pd.concat(acc[hz]).groupby(level=0).mean() for hz in HZ}; M24 = pd.concat(a24).groupby(level=0).mean()
    for hz in HZ:
        E['x%d' % hz] = E['f%d' % hz] - MK[hz].reindex(E.t.values).values
    E['mkt'] = M24.reindex(E.t.values).values; E['te'] = E.t >= S.T_L; hits = []

    def line(lab, g, need):
        a = g[~g.te]; b = g[g.te]
        if min(len(a), len(b)) < need:
            print('   %-34s мало подій (%d / %d)' % (lab, len(a), len(b))); return False
        out = '   %-34s n %4d / %4d |' % (lab, len(a), len(b)); ok = False
        for hz, thr, tk in ((4, None, None), (24, .015, 't24'), (72, .03, 't72')):
            v = g['x%d' % hz].dropna(); t = tclu(v.values, g.loc[v.index].t.values); out += ' %d год: %+5.2f / %+5.2f%% (t %+.1f) |' % (hz, a['x%d' % hz].mean() * 100, b['x%d' % hz].mean() * 100, t)
            if thr and a['x%d' % hz].mean() >= thr and b['x%d' % hz].mean() >= thr and t >= 3 and a[tk].mean() > 0 and b[tk].mean() > 0:
                ok = True
        print(out + ' угода 15/15/24 год: %+5.2f / %+5.2f%% | 20/30/72 год: %+5.2f / %+5.2f%%%s' % (a.t24.mean() * 100, b.t24.mean() * 100, a.t72.mean() * 100, b.t72.mean() * 100, '  ← ЗАРАХОВАНО' if ok else ''))
        return ok

    for lab, k, thr in DEFS:
        g = E[E.k == lab]; q = g[~g.pump]; print('\n%s: усіх подій %d; не після пампу %d (медіана обвалу %.0f%%), після пампу %d' % (lab, len(g), len(q), q['drop'].median() * 100, g.pump.sum()))
        for nm, sub, need in (('не після пампу — усі', q, 100), ('  обвал лише монети', q[q.mkt > -.05], 60), ('  обвал разом із ринком', q[q.mkt <= -.05], 60), ('  OI змили (>= −15%)', q[q.doi <= -.15], 60), ('  OI не впав', q[q.doi > -.15], 60)):
            if line(nm, sub, need):
                hits.append((lab, nm.strip()))
        line('після пампу (описово)', g[g.pump], 60)
    print('\nЗараховано:', hits or 'нічого'); E.to_pickle('/tmp/ws3/bd_ev.pkl')


if __name__ == '__main__':
    assert S.CG3; main()
