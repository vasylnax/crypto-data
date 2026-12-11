"""BDS (HYPOTHESES.md 11.12.2026): обвал → відскок на X% від мінімуму → шорт. ST_SUP=cg3 python3 research/bds_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, dx_run as DX
from bd_run import DEFS, tclu

BN = (.10, .20, .30); HZ = (24, 72, 168); TRD = (('t72', .15, .15, 72), ('t168', .20, .30, 168))


def main():
    names = S.all_names(); acc = {h: [] for h in HZ}; a24 = []; ev = []; ndrop = 0
    for s in names:
        df = S.load_st(s); df = df.loc[:df.c.last_valid_index()]; h, l, c = (df[x].values.astype(float) for x in ('h', 'l', 'c')); n = len(c); g = df.index.values
        if n < 400:
            continue
        F = {}
        for hz in HZ:
            f = np.full(n, np.nan); f[:n - hz] = c[hz:] / c[:n - hz] - 1; F[hz] = f; ok = np.isfinite(f); acc[hz].append(pd.Series(f[ok].astype(np.float32), index=g[ok]))
        b = np.full(n, np.nan); b[24:] = c[24:] / c[:-24] - 1; ok = np.isfinite(b); a24.append(pd.Series(b[ok].astype(np.float32), index=g[ok]))
        P = np.cumsum(np.nan_to_num(df.fr.values)); qv = pd.Series(df.qv.values).rolling(24).sum().values; cand = {}
        for lab, k, thr in DEFS:
            r = np.full(n, np.nan); r[k:] = c[k:] / c[:-k] - 1
            for i in np.flatnonzero(r <= thr):
                cand.setdefault(int(i), k)                              # перша (найкоротша) умова, що спрацювала в цю годину
        last = -10 ** 9
        for i in sorted(cand):
            k = cand[i]; j = i - k
            if i - last < 72 or j < 170 or i >= n - 3 or not (qv[j] >= 3e6):
                continue
            p72 = c[j] / c[j - 72] - 1; p168 = c[j] / c[j - 168] - 1
            if not (np.isfinite(p72) and np.isfinite(p168)):
                continue
            last = i; ndrop += 1; pump = bool(p72 > .20 or p168 > .30); lo = l[i] if l[i] > 0 else c[i]; done = set()
            for m in range(i + 1, min(i + 73, n - 2)):
                if l[m] > 0 and l[m] < lo:
                    lo = l[m]
                if not (c[m] > 0) or c[m] >= c[j]:
                    continue
                for x in BN:
                    if x not in done and c[m] >= lo * (1 + x):
                        done.add(x); rec = {'x': x, 's': s, 't': int(g[m]), 't_drop': int(g[i]), 'pump': pump, 'wait': m - i, 'below': c[m] / c[j] - 1}
                        for hz in HZ:
                            rec['f%d' % hz] = F[hz][m]
                        for nm, st, tp, hd in TRD:
                            rec[nm] = DX.dyn(h, l, c, P, m, -1, st, tp, hd, 0, 0, 0, S.COST, S.SLIP, True)[0]
                        ev.append(rec)
    E = pd.DataFrame(ev); MK = {hz: pd.concat(acc[hz]).groupby(level=0).mean() for hz in HZ}; M24 = pd.concat(a24).groupby(level=0).mean()
    for hz in HZ:
        E['x%d' % hz] = -(E['f%d' % hz] - MK[hz].reindex(E.t.values).values)
    E['mkt'] = M24.reindex(E.t_drop.values).values; E['te'] = E.t >= S.T_L; hits = []; print('обвалів %d' % ndrop)
    for x in BN:
        g = E[E.x == x]; print('\nВідскок +%d%% від мінімуму: подій %d (%.0f%% обвалів), чекати в середньому %.0f год, ціна в момент входу %.0f%% від рівня перед обвалом' % (x * 100, len(g), len(g) / ndrop * 100, g.wait.mean(), g.below.mean() * 100))
        for nm, sub, need in (('усі', g, 100), ('не після пампу, лише монета', g[~g.pump & (g.mkt > -.05)], 60), ('не після пампу, разом із ринком', g[~g.pump & (g.mkt <= -.05)], 60), ('після пампу, лише монета', g[g.pump & (g.mkt > -.05)], 60), ('після пампу, разом із ринком', g[g.pump & (g.mkt <= -.05)], 60)):
            a = sub[~sub.te]; b = sub[sub.te]
            if min(len(a), len(b)) < need:
                print('   %-32s мало подій (%d / %d)' % (nm, len(a), len(b))); continue
            out = '   %-32s n %4d / %4d |' % (nm, len(a), len(b)); ok = False
            for hz, thr, tk in ((24, None, None), (72, .015, 't72'), (168, .03, 't168')):
                v = sub['x%d' % hz].dropna(); t = tclu(v.values, sub.loc[v.index].t.values); out += ' %d год: %+5.2f / %+5.2f%% (t %+.1f) |' % (hz, a['x%d' % hz].mean() * 100, b['x%d' % hz].mean() * 100, t)
                if thr and a['x%d' % hz].mean() >= thr and b['x%d' % hz].mean() >= thr and t >= 3 and a[tk].mean() > 0 and b[tk].mean() > 0:
                    ok = True
            print(out + ' угода 15/15/72 год: %+5.2f / %+5.2f%% | 20/30/7 діб: %+5.2f / %+5.2f%%%s' % (a.t72.mean() * 100, b.t72.mean() * 100, a.t168.mean() * 100, b.t168.mean() * 100, '  ← ЗАРАХОВАНО' if ok else ''))
            if ok:
                hits.append((x, nm))
    print('\nЗараховано:', hits or 'нічого'); E.to_pickle('/tmp/ws3/bds_ev.pkl')


if __name__ == '__main__':
    assert S.CG3; main()
