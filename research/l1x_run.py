"""Лонг L1: інші пороги OI/кап і стакан (питання користувача 10.12.2026; описово, після багатьох переглядів)."""
import glob, math, os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
import bth_lib as L, trap_run as TP
from search_run import DIRS, T_Y2, T_L, SKIP
from tt_run import TRADFI
from pm_run import supply_map
from oml_run import long_out
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'liq_run.py')).read()
exec("W=168; LEV=(10,25,50)\n" + src.split("W=168; LEV=(10,25,50)")[1].split("def first(")[0])
TH = (0.05, 0.1, 0.15, 0.2, 0.3, 0.5)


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
    SUP = supply_map(last); rows = []
    for (s, yi), df in D.items():
        if s not in SUP:
            continue
        lo, hi = {0: (0, T_Y2), 1: (T_Y2, T_L), 2: (T_L, 10 ** 9)}[yi]
        t = df.index.values; c = df.c; qv24 = df.qv.rolling(24).sum().values; om = (df.oi / SUP[s]).values
        ok = (t >= lo) & (t < hi) & (qv24 >= 3e6) & np.isfinite(c.values) & (t <= t.max() - 340)
        if not (ok & (np.nan_to_num(om) >= min(TH))).any():
            continue
        lo90 = (c / df.l.rolling(2160, min_periods=1500).min() - 1).values; mp = TP.feats(s, yi)['maxpump90'].reindex(df.index).values
        up, dn = liq(df); ratio = up / (dn + 1e-9)
        h, l, cv, fr = (df[k].values.astype(np.float64) for k in ('h', 'l', 'c', 'fr'))
        for th in TH:
            free = -1
            for i in np.flatnonzero(ok & (np.nan_to_num(om) >= th)):
                if i < free:
                    continue
                free = i + 168
                rows.append(dict(th=th, s=s, yi=yi, t=int(t[i]), om=om[i], lo=lo90[i], mp=mp[i], liq=ratio[i], f=df.flast.values[i] * 100,
                                 oiusd=df.oi.values[i] * c.values[i], r=long_out(h, l, cv, fr, i, 0.3, 1.0, 336)))
    X = pd.DataFrame(rows); X = X[X.yi >= 1].copy()
    mid = X[X.yi == 2].t.median(); X['p'] = np.where(X.yi == 1, 1, np.where(X.t < mid, 2, 3))
    X.to_pickle('/tmp/l1x.pkl')
    print('ПОРІГ OI / капіталізація (стоп 30 / тейк 100% / 14 діб; П1 = 11.2024–10.2025, П2/П3 — половини останнього року)')
    for th in TH:
        Y = X[X.th == th]; A = Y[(Y.lo >= 0.865) & (Y.mp <= 0.895)]; AL = A[A.liq > 0.39]
        for lab, Z in (('усі події', Y), ('кандидат A', A), ('A + карта ліквідацій', AL)):
            v = Z.r.dropna().sort_values()
            print('  >= %-5s %-22s %5d угод (%4.1f/тижд.): %+6.1f%% | П1 %+6.1f%% | П2 %+6.1f%% | П3 %+6.1f%% | без 5 найкращих %+5.1f%%'
                  % (th, lab, len(v), len(v) / 104, v.mean() * 100, *(Z.r[Z.p == p].mean() * 100 for p in (1, 2, 3)), v.iloc[:-5].mean() * 100 if len(v) > 10 else np.nan))


if __name__ == '__main__':
    main()
