"""WK (HYPOTHESES.md 10.12.2026): щогодини лімітка на продаж на X% над закриттям попередньої години — ловимо голки."""
import glob, os, sys, math, itertools, pickle; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import numpy as np, pandas as pd
from numba import njit
import bth_lib as L
from search_run import DIRS, T_Y2, T_L, SKIP
from tt_run import TRADFI
from oml_run import tweek

XS = (0.03, 0.05, 0.08, 0.12); YS = (0.02, 0.03, 0.05); ZS = (0.05, 0.08, 0.12)
COST, SLIP, HOLD = 0.001, 0.003, 24
OPT = os.environ.get('WK_OPT', '') == '1'          # оптимістична межа (у годині з тейком і стопом — тейк першим)


@njit
def wick(o, h, l, c, P, ok, X, Y, Z, out_t, out_p, out_k, opt=False):
    """Повертає кількість угод; out_t — година входу, out_p — результат, out_k — 1 тейк, −1 стоп, 0 час."""
    n = len(c); m = 0; i = 1
    while i < n - HOLD - 2:
        if not ok[i] or not (c[i - 1] > 0) or not (h[i] > 0):
            i += 1; continue
        e = c[i - 1] * (1 + X)
        if h[i] < e:
            i += 1; continue
        st = e * (1 + Z); tp = e * (1 - Y); res = 0.0; k = 0; j = i
        if opt and c[i] <= tp:                                        # оптимістична межа: тейк у годині входу важливіший за стоп
            res = Y; k = 1
        elif h[i] >= st:
            res = -Z - SLIP; k = -1
        elif c[i] <= tp:
            res = Y; k = 1
        else:
            j = i + 1; done = False
            while j <= i + HOLD:
                if h[j] > 0:
                    if opt and l[j] <= tp:
                        res = Y; k = 1; done = True; break
                    if h[j] >= st:
                        res = -Z - SLIP; k = -1; done = True; break
                    if l[j] <= tp:
                        res = Y; k = 1; done = True; break
                j += 1
            if not done:
                j = i + HOLD; q = j
                while q > i and not (c[q] > 0):
                    q -= 1
                res = 1 - c[q] / e; k = 0
        fs = P[j + 1] - P[i + 1] if j + 1 > i + 1 else 0.0           # фандинг: розрахунки після години входу до виходу
        out_t[m] = i; out_p[m] = max(res - COST + fs, -Z - SLIP - COST); out_k[m] = k; m += 1
        i = j + 1
    return m


@njit
def base_short(h, l, c, P, idx, Y, Z, out):
    """Шорт по ринку на закритті години idx[k] з тими самими тейком/стопом/24 год."""
    for k in range(len(idx)):
        i = idx[k]; e = c[i]; st = e * (1 + Z); tp = e * (1 - Y); res = np.nan; j = i + 1
        while j <= i + HOLD:
            if h[j] > 0:
                if h[j] >= st:
                    res = -Z - SLIP; break
                if l[j] <= tp:
                    res = Y; break
            j += 1
        if res != res:
            j = i + HOLD; q = j
            while q > i and not (c[q] > 0):
                q -= 1
            res = 1 - c[q] / e
        out[k] = max(res - COST - 0.0015 + (P[j + 1] - P[i + 2]), -Z - SLIP - COST)   # по ринку дорожче на 0.15%


def main():
    D = []
    for d, yi in DIRS:
        lo, hi = {0: (0, T_Y2), 1: (T_Y2, T_L), 2: (T_L, 10 ** 9)}[yi]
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
            t = df.index.values; qv = df.qv.rolling(24).sum().shift(1).values
            ok = (t >= lo) & (t < hi) & (qv >= 3e6) & (t <= t.max() - HOLD - 3)
            arr = tuple(np.nan_to_num(df[k].values.astype(np.float64), nan=0.0) for k in ('o', 'h', 'l', 'c'))
            P = np.concatenate([[0.0], np.cumsum(df.fr.values)])
            D.append((s, yi, t, arr, P, ok))
    print('монет-років', len(D), flush=True)
    res = {}; buf = [np.empty(20000, np.int64), np.empty(20000), np.empty(20000, np.int64)]
    for X, Y, Z in itertools.product(XS, YS, ZS):
        rows = []
        for s, yi, t, (o, h, l, c), P, ok in D:
            m = wick(o, h, l, c, P, ok, X, Y, Z, *buf, OPT)
            for k in range(m):
                rows.append((s, yi, int(t[buf[0][k]]), buf[1][k], int(buf[2][k])))
        res[(X, Y, Z)] = pd.DataFrame(rows, columns=['s', 'yi', 't', 'pn', 'k'])
    # база: шорт будь-якої монети по ринку раз на добу (00:00 UTC) з тими самими Y/Z
    B = {}
    for Y, Z in itertools.product(YS, ZS):
        rows = []
        for s, yi, t, (o, h, l, c), P, ok in D:
            idx = np.flatnonzero(ok & (t % 24 == 23) & (c > 0)).astype(np.int64)
            out = np.empty(len(idx)); base_short(h, l, c, P, idx, Y, Z, out)
            rows += [(yi, v) for v in out]
        B[(Y, Z)] = pd.DataFrame(rows, columns=['yi', 'pn'])
    pickle.dump(dict(res=res, B=B), open('/tmp/wk%s.pkl' % ('_opt' if OPT else ''), 'wb'))

    def yrs(Z):
        return [Z[Z.yi == y].pn.mean() * 100 for y in (0, 1, 2)]

    print('\nУСІ ВАРІАНТИ (на угоду, роки 2023-24 / 2024-25 / ост. рік; угод на рік; тейків; база «шорт будь-чого»):')
    cand = []
    for (X, Y, Z), R in res.items():
        a = R[R.yi < 2]; tw = tweek(a.pn.values, a.t.values) if len(a) > 10 else np.nan; y = yrs(R); b = yrs(B[(Y, Z)])
        print('  лімітка +%2d%%, тейк %d%%, стоп %2d%%: %+5.2f / %+5.2f / %+5.2f | угод %5d / %5d / %5d | тейків %2d%% | t навч. %4.1f | база %+5.2f / %+5.2f / %+5.2f'
              % (X * 100, Y * 100, Z * 100, *y, *(int((R.yi == k).sum()) for k in (0, 1, 2)), (R.k == 1).mean() * 100, tw, *b))
        if y[0] > 0 and y[1] > 0 and tw >= 2:
            cand.append((a.pn.mean(), X, Y, Z))
    cand.sort(reverse=True)
    print('\nВідібрано на навчанні: %d варіантів; перевірка трьох найкращих:' % len(cand))
    for _, X, Y, Z in cand[:3]:
        R = res[(X, Y, Z)]; v = R[R.yi == 2]; tt = v.t.values; mid = np.median(tt); tw = tweek(v.pn.values, tt)
        h1, h2 = v[tt < mid].pn.mean() * 100, v[tt >= mid].pn.mean() * 100
        ok = len(v) >= 100 and v.pn.mean() > 0 and tw >= 2 and h1 > 0 and h2 > 0
        print('  лімітка +%d%%, тейк %d%%, стоп %d%%: %d угод, %+.2f%% на угоду, t %.1f, половини %+.2f / %+.2f, тейків %d%% → %s'
              % (X * 100, Y * 100, Z * 100, len(v), v.pn.mean() * 100, tw, h1, h2, (v.k == 1).mean() * 100, 'ЗАРАХОВАНО' if ok else 'не зараховано'))


if __name__ == '__main__':
    main()
