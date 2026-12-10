"""OML (HYPOTHESES.md 10.12.2026): лонг, коли OI / капіталізація великі. Потрібні /tmp/bth_* і /tmp/cg.json. Запуск: python3 research/oml_run.py"""
import glob, math, os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
from numba import njit
import bth_lib as L
from search_run import DIRS, T_Y2, T_L, SKIP, COST, SLIP
from tt_run import TRADFI
from pm_run import supply_map

EX = [(st, tp, hd) for st in (0.08, 0.15, 0.3, 0.5) for tp in (0.12, 0.3, 0.5, 1.0, 2.0, 1e9) for hd in (24, 72, 168, 336)]
EXN = ['стоп %d%% / %s / %d діб' % (st * 100, 'тейк %d%%' % (tp * 100) if tp < 1e6 else 'без тейка', hd // 24) for st, tp, hd in EX]
TH = (0.2, 0.5, 1.0)


@njit(cache=True)
def long_out(h, l, c, fr, i, stop, tp, hold):
    e = c[i]; N = len(c)
    if not (e > 0) or i + hold + 1 >= N:
        return np.nan
    pn = np.nan; je = -1; tm = False
    for j in range(i + 1, i + hold + 1):
        if not (h[j] > 0) or not (l[j] > 0):
            continue
        if l[j] <= e * (1 - stop):
            pn = -stop - SLIP; je = j; break
        if h[j] >= e * (1 + tp):
            pn = tp; je = j; break
    if je < 0:
        je = i + hold; tm = True; q = je
        while q > i and not (c[q] > 0):
            q -= 1
        if q == i:
            return np.nan
        pn = c[q] / e - 1
    fs = 0.0
    for q in range(i + 2, min(je + (2 if tm else 1), N)):
        fs += fr[q]
    return max(pn - COST - fs, -stop - SLIP)


def tweek(v, t):
    wk = t // 168; u, inv = np.unique(wk, return_inverse=True); ws = np.bincount(inv, weights=v)
    return ws.mean() / (ws.std(ddof=1) / math.sqrt(len(ws))) if len(ws) > 2 and ws.std() > 0 else np.nan


def main():
    D = {}; last = {}
    for d, yi in DIRS:
        for fn in sorted(glob.glob(d + '/*.npz')):
            s = os.path.basename(fn)[:-4]
            if s in SKIP or s in TRADFI:
                continue
            try:
                df = L.load(fn)
            except Exception:  # noqa: BLE001
                continue
            ix = pd.RangeIndex(int(df.index.min()), int(df.index.max()) + 1); df = df.reindex(ix); df['fr'] = df.fr.fillna(0.0)
            if df.c.notna().sum() < 24 * 30:
                continue
            D[(s, yi)] = df
            if yi == 2:
                cc = df.c.dropna(); last[s] = float(cc.iloc[-1]) if len(cc) else None
    SUP = supply_map(last); print('монет з капіталізацією:', len(SUP))
    ev = {th: [] for th in TH}; arrs = {}
    for (s, yi), df in D.items():
        if s not in SUP:
            continue
        lo, hi = {0: (0, T_Y2), 1: (T_Y2, T_L), 2: (T_L, 10 ** 9)}[yi]
        t = df.index.values; c = df.c; qv24 = df.qv.rolling(24).sum().values
        om = (df.oi / SUP[s]).values                                     # OI у монетах / монет в обігу = OI $ / кап.
        ok = (t >= lo) & (t < hi) & (qv24 >= 3e6) & np.isfinite(c.values) & (t <= t.max() - 340)
        h, l, cv, fr = (df[k].values.astype(np.float64) for k in ('h', 'l', 'c', 'fr'))
        arrs[(s, yi)] = (ok, h, l, cv, fr, t)
        for th in TH:
            free = -1
            for i in np.flatnonzero(ok & (np.nan_to_num(om) >= th)):
                if i < free:
                    continue
                free = i + 168
                ev[th].append((s, yi, int(t[i]), [long_out(h, l, cv, fr, i, st, tp, hd) for st, tp, hd in EX], float(om[i])))
    pd.to_pickle(ev, '/tmp/oml_ev.pkl')
    print('\nНАВЧАННЯ:')
    sel = []
    for th, E in ev.items():
        T = pd.DataFrame([(s, yi, tt) for s, yi, tt, _, _ in E], columns=['s', 'yi', 't']); V = np.array([v for _, _, _, v, _ in E], float)
        tr = T.yi.values < 2; best = None; top = []
        for j in range(len(EX)):
            v = V[tr, j]; g = np.isfinite(v)
            if g.sum() < 40:
                continue
            tw = tweek(v[g], T.t.values[tr][g]); y0, y1 = np.nanmean(V[T.yi.values == 0, j]) * 100, np.nanmean(V[T.yi.values == 1, j]) * 100
            top.append((tw, j, np.nanmean(v) * 100, y0, y1))
            if y0 > 0 and y1 > 0 and tw >= 2 and (best is None or tw > best[0]):
                best = (tw, j, np.nanmean(v) * 100, y0, y1)
        top.sort(reverse=True)
        print('OI/кап >= %.1f: подій %d (навч. %d, рік1 %d, рік2 %d, ост. рік %d)' % (th, len(T), tr.sum(), (T.yi == 0).sum(), (T.yi == 1).sum(), (T.yi == 2).sum()))
        for tw, j, m, y0, y1 in top[:3]:
            print('    %-30s %+.2f%% (роки %+.2f / %+.2f), t %.1f' % (EXN[j], m, y0, y1, tw))
        print('    → %s' % ('відібрано: ' + EXN[best[1]] if best else 'жоден вихід не пройшов'))
        if best:
            sel.append((th, best[1], T, V))
    print('\nПЕРЕВІРКА (останній рік, один раз):')
    for th, j, T, V in sel:
        te = T.yi.values == 2; v = V[te, j]; g = np.isfinite(v); v = v[g]; tt = T.t.values[te][g]
        if len(v) < 3:
            print('OI/кап >= %.1f: угод %d' % (th, len(v))); continue
        st, tp, hd = EX[j]; bas = []
        for t0 in tt:
            vals = []
            for (s, yi), (ok, h, l, cv, fr, t) in arrs.items():
                if yi != 2:
                    continue
                i = int(t0 - t[0])
                if 0 <= i < len(t) and ok[i]:
                    x = long_out(h, l, cv, fr, i, st, tp, hd)
                    if x == x:
                        vals.append(x)
            bas.append(np.mean(vals) if vals else np.nan)
        ex = v - np.array(bas); mid = np.median(tt); h1, h2 = v[tt < mid].mean() * 100, v[tt >= mid].mean() * 100
        tw = tweek(v, tt); passed = len(v) >= 30 and v.mean() * 100 >= 1 and tw >= 2 and h1 > 0 and h2 > 0 and np.nanmean(ex) > 0
        print('OI/кап >= %.1f, %s: угод %d, %+.2f%% на угоду, плюсових %.0f%%, t по тижнях %.1f, половини %+.2f / %+.2f, надлишок над лонгом тих самих монет %+.2f в.п. (t %.1f) → %s'
              % (th, EXN[j], len(v), v.mean() * 100, (v > 0).mean() * 100, tw, h1, h2, np.nanmean(ex) * 100, tweek(np.nan_to_num(ex), tt), 'ЗАРАХОВАНО' if passed else 'не зараховано'))


if __name__ == '__main__':
    main()
