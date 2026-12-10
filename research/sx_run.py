"""SX (HYPOTHESES.md 10.12.2026): шорт після піку з OI, що тане (SA), і при різкому рості OI зі сповзанням ціни (SB)."""
import glob, math, os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
import bth_lib as L
from search_run import DIRS, T_Y2, T_L, SKIP
from tt_run import TRADFI
from pm_run import short_out, supply_map
from oml_run import tweek

EX = [(st, tp, hd) for st in (0.15, 0.30) for tp in (0.30, 0.50) for hd in (168, 336, 720)]
EXN = ['стоп %d / тейк %d / %d дн' % (st * 100, tp * 100, hd // 24) for st, tp, hd in EX]
EVN = ['SA1 пік пройдено, OI −30%', 'SA2 пік пройдено, OI −50%', 'SA3 SA1 + OI >= 20% кап.', 'SB1 OI +50% за 72 год, ціна сповзає', 'SB2 OI +100% за 7 днів, ціна сповзає', 'SB3 SB1 + OI >= 20% кап.']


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
    SUP = supply_map(last); ev = {k: [] for k in EVN}; base = {}
    for (s, yi), df in D.items():
        lo, hi = {0: (0, T_Y2), 1: (T_Y2, T_L), 2: (T_L, 10 ** 9)}[yi]
        t = df.index.values; c = df.c; oi = df.oi; qv = df.qv.rolling(24).sum().values
        ok = (t >= lo) & (t < hi) & (qv >= 3e6) & np.isfinite(c.values) & (t <= t.max() - 722)
        lo90 = c / df.l.rolling(2160, min_periods=1500).min(); hi7 = c / df.h.rolling(168, min_periods=120).max() - 1
        oimax7 = oi.rolling(168, min_periods=120).max(); oir = oi / oimax7
        sup = SUP.get(s); om_pk = (oimax7 / sup).values if sup else np.full(len(df), np.nan); om = (oi / sup).values if sup else np.full(len(df), np.nan)
        oi72 = (oi / oi.shift(72) - 1).values; r72 = (c / c.shift(72) - 1).values; oi7 = (oi / oi.shift(168) - 1).values; r7 = (c / c.shift(168) - 1).values
        sa = (lo90.values >= 2) & (hi7.values <= -0.10) & (hi7.values >= -0.35)
        conds = [sa & (oir.values <= 0.7), sa & (oir.values <= 0.5), sa & (oir.values <= 0.7) & (om_pk >= 0.2),
                 (oi72 >= 0.5) & (r72 <= -0.02) & (r72 >= -0.15), (oi7 >= 1.0) & (r7 <= -0.03) & (r7 >= -0.20), (oi72 >= 0.5) & (r72 <= -0.02) & (r72 >= -0.15) & (om >= 0.2)]
        h, l, cv, fr = (df[k].values.astype(np.float64) for k in ('h', 'l', 'c', 'fr'))
        for k, m in zip(EVN, conds):
            free = -1
            for i in np.flatnonzero(ok & np.nan_to_num(m, nan=0).astype(bool)):
                if i < free:
                    continue
                free = i + 168
                ev[k].append((s, yi, int(t[i]), [short_out(h, l, cv, fr, i, *x) for x in EX]))
        base[(s, yi)] = (ok, h, l, cv, fr, t)
    print('НАВЧАННЯ (2023-11…2025-10):'); sel = []
    for k, E in ev.items():
        if not E:
            print('  %-40s подій нема' % k); continue
        T = pd.DataFrame([(s, yi, tt) for s, yi, tt, _ in E], columns=['s', 'yi', 't']); V = np.array([v for *_, v in E], float); tr = T.yi.values < 2
        best = None; top = None
        for j in range(len(EX)):
            v = V[tr, j]; g = np.isfinite(v)
            if g.sum() < 30:
                continue
            tw = tweek(v[g], T.t.values[tr][g]); y0, y1 = np.nanmean(V[T.yi.values == 0, j]) * 100, np.nanmean(V[T.yi.values == 1, j]) * 100
            if top is None or tw > top[0]:
                top = (tw, j, np.nanmean(v) * 100, y0, y1)
            if y0 > 0 and y1 > 0 and tw >= 2 and (best is None or tw > best[0]):
                best = (tw, j, np.nanmean(v) * 100, y0, y1)
        print('  %-40s подій %4d (навч. %4d, ост. рік %4d) | найкращий: %s %+.2f%% (роки %+.2f / %+.2f), t %.1f → %s'
              % (k, len(T), tr.sum(), (T.yi == 2).sum(), EXN[top[1]] if top else '-', top[2] if top else np.nan, top[3] if top else np.nan, top[4] if top else np.nan, top[0] if top else np.nan,
                 'відібрано' if best else 'не пройшов'))
        if best:
            sel.append((k, best[1], T, V))
    print('\nПЕРЕВІРКА (останній рік, один раз):')
    for k, j, T, V in sel:
        te = T.yi.values == 2; v = V[te, j]; g = np.isfinite(v); v = v[g]; tt = T.t.values[te][g]
        if len(v) < 3:
            print('  %s: угод %d' % (k, len(v))); continue
        st, tp, hd = EX[j]; bas = []
        for t0 in tt:
            vals = []
            for (s, yi), (ok, h, l, cv, fr, t) in base.items():
                if yi != 2:
                    continue
                i = int(t0 - t[0])
                if 0 <= i < len(t) and ok[i]:
                    x = short_out(h, l, cv, fr, i, st, tp, hd)
                    if x == x:
                        vals.append(x)
            bas.append(np.mean(vals) if vals else np.nan)
        ex = v - np.array(bas); mid = np.median(tt); h1, h2 = v[tt < mid].mean() * 100, v[tt >= mid].mean() * 100; tw = tweek(v, tt)
        ok_ = len(v) >= 30 and v.mean() * 100 >= 2 and tw >= 2 and h1 > 0 and h2 > 0 and np.nanmean(ex) > 0
        print('  %-40s %s: угод %d, %+.2f%% на угоду, плюсових %.0f%%, t %.1f, половини %+.2f / %+.2f, надлишок над шортом будь-чого %+.2f в.п. → %s'
              % (k, EXN[j], len(v), v.mean() * 100, (v > 0).mean() * 100, tw, h1, h2, np.nanmean(ex) * 100, 'ЗАРАХОВАНО' if ok_ else 'не зараховано'))


if __name__ == '__main__':
    main()
