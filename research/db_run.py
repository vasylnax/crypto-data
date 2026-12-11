"""DB (HYPOTHESES.md 11.12.2026): «подвійне дно» на годинних свічках. ST_SUP=cg3 python3 research/db_run.py"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
from numba import njit
import st_lib as S, dx_run as DX

HZ = (24, 72, 168)


@njit(cache=True)
def find(h, l, c, low30, reb, zone):
    """Години-події: (t, t1, B1, підйом між доньями, падіння за 48 год до першого дна)."""
    n = len(c); out = []; last = -10 ** 9
    for t in range(1100, n):
        if not (c[t] > 0) or t - last < 168:
            continue
        b1 = 1e300; t1 = -1
        for j in range(t - 336, t - 47):
            if l[j] > 0 and l[j] < b1:
                b1 = l[j]; t1 = j
        if t1 < 0 or not (c[t] <= zone * b1) or not (c[t - 1] > zone * b1):
            continue
        if not (low30[t1] > 0) or l[t1] > low30[t1] * 1.0000001:
            continue
        mx = 0.0; mn = 1e300
        for j in range(t1 + 1, t + 1):
            if h[j] > mx:
                mx = h[j]
            if l[j] > 0 and l[j] < mn:
                mn = l[j]
        if mx < reb * b1 or mn < 0.97 * b1:
            continue
        hi48 = 0.0
        for j in range(t1 - 48, t1):
            if h[j] > hi48:
                hi48 = h[j]
        out.append((t, t1, b1, mx / b1 - 1, b1 / hi48 - 1 if hi48 > 0 else 0.0)); last = t
    return out


def tweek(v, t):
    g = pd.DataFrame({'v': v - v.mean(), 'w': t // 168}).groupby('w').v.sum().values
    return v.mean() / max(np.sqrt((g ** 2).sum()) / len(v), 1e-12)


def main(reb=1.30, zone=1.10, quiet=False):
    names = S.all_names(); T0 = None; rows = []; acc = {}
    for ci, s in enumerate(names):
        df = S.load_st(s); df = df.loc[:df.c.last_valid_index()]
        if len(df) < 1500:
            continue
        h, l, c = (df[q].values.astype(np.float64) for q in ('h', 'l', 'c')); t0 = int(df.index[0]); n = len(c); P = np.cumsum(np.nan_to_num(df.fr.values.astype(np.float64)))
        low30 = pd.Series(np.where(l > 0, l, np.nan)).rolling(720, min_periods=600).min().values
        F = {}
        for hz in HZ:
            f = np.full(n, np.nan); f[:n - hz] = c[hz:] / c[:n - hz] - 1; F[hz] = f
        hs = pd.Series(h); ls = pd.Series(np.where(l > 0, l, np.nan))
        mx7 = hs[::-1].rolling(168, min_periods=100).max()[::-1].shift(-1).values / c - 1; mn7 = ls[::-1].rolling(168, min_periods=100).min()[::-1].shift(-1).values / c - 1
        g = np.arange(t0, t0 + n)
        for k, v in (('f24', F[24]), ('f72', F[72]), ('f168', F[168]), ('p20', (mx7 >= 0.20).astype(float) + 0 * mx7), ('d10', (mn7 <= -0.10).astype(float) + 0 * mn7)):
            a = acc.setdefault(k, {}); ok = np.isfinite(v)
            a.setdefault('s', []).append(pd.Series(v[ok], index=g[ok]))
        for (t, t1, b1, rb, dr) in find(h, l, c, low30, reb, zone):
            e = c[t]; ra, ja = DX.dyn(h, l, c, P, t, 1, max(1 - 0.95 * b1 / e, 0.005), 0.30, 168, 0, 0, 0, S.COST, S.SLIP, False); rb_, jb = DX.dyn(h, l, c, P, t, 1, 0.20, 0.50, 336, 0, 0, 0, S.COST, S.SLIP, False)
            rows.append((s, t0 + t, b1, e / b1 - 1, rb, dr, (t - t1) / 24, F[24][t], F[72][t], F[168][t], mx7[t], mn7[t], ra, rb_))
    E = pd.DataFrame(rows, columns=['s', 't', 'b1', 'above', 'reb', 'drop48', 'days', 'f24', 'f72', 'f168', 'mx7', 'mn7', 'ra', 'rb'])
    M = {k: pd.concat(a['s']).groupby(level=0).mean() for k, a in acc.items()}
    for k in ('f24', 'f72', 'f168'):
        E['x' + k[1:]] = E[k] - M[k].reindex(E.t.values).values
    E['cp20'] = M['p20'].reindex(E.t.values).values; E['cd10'] = M['d10'].reindex(E.t.values).values; E['te'] = E.t >= S.T_L
    if quiet:
        return E
    print('подій %d (навчання %d, останній рік %d), монет %d; медіана: між доньями %.1f діб, підйом між ними +%.0f%%, вхід на %.1f%% вище першого дна' % (len(E), (~E.te).sum(), E.te.sum(), E.s.nunique(), E.days.median(), E.reb.median() * 100, E.above.median() * 100))

    def line(lab, g):
        if len(g) < 20:
            print('  %-44s n %4d — мало' % (lab, len(g))); return
        o = '  %-44s n %4d | ' % (lab, len(g))
        for k, nm in (('x24', '24 год'), ('x72', '72 год'), ('x168', '7 діб')):
            v = g[k].dropna(); o += '%s %+.2f%% (t %+.1f) | ' % (nm, v.mean() * 100, tweek(v.values, g.loc[v.index, 't'].values))
        o += 'ріст 20%%+ за 7 діб: %.0f%% (звичайно %.0f%%) | пробій дна на 10%%+: %.0f%% (звичайно %.0f%%) | угода А %+.2f%%, Б %+.2f%%' % (
            (g.mx7 >= .2).mean() * 100, g.cp20.mean() * 100, (g.mn7 <= -.1).mean() * 100, g.cd10.mean() * 100, g.ra.mean() * 100, g.rb.mean() * 100)
        print(o)
    a, b = E[~E.te], E[E.te]; line('навчання (до 01.11.2025)', a); line('останній рік', b); line('разом', E)
    ok = len(E) >= 150
    for k, thr in (('x72', 0.015), ('x168', 0.015)):
        va, vb = a[k].dropna(), b[k].dropna(); ok &= va.mean() >= thr and tweek(va.values, a.loc[va.index, 't'].values) >= 3 and vb.mean() > 0 and tweek(vb.values, b.loc[vb.index, 't'].values) >= 2
    ok &= (a.ra.mean() >= 0.01 and b.ra.mean() >= 0.01) or (a.rb.mean() >= 0.01 and b.rb.mean() >= 0.01)
    print('Критерій:', 'ЗАРАХОВАНО' if ok else 'НЕ ПРОЙДЕНО')
    print('Угоди: А (стоп під дном, тейк +30%%, 7 діб): плюсових %.0f%%, стопів %.0f%% | Б (стоп 20%%, тейк +50%%, 14 діб): плюсових %.0f%%' % ((E.ra > 0).mean() * 100, (E.ra < -0.04).mean() * 100, (E.rb > 0).mean() * 100))
    print('\nОписово:'); line('підйом між доньями >= 50%', E[E.reb >= .5]); line('підйом між доньями 30–50%', E[E.reb < .5]); line('перше дно — обвал (>= −25% за 48 год)', E[E.drop48 <= -.25]); line('перше дно без обвалу', E[E.drop48 > -.25])
    line('обвал + підйом >= 50% (як SYN)', E[(E.drop48 <= -.25) & (E.reb >= .5)]); line('вхід у зоні <= 5% над дном', E[E.above <= .05]); line('між доньями <= 5 діб', E[E.days <= 5]); line('між доньями > 5 діб', E[E.days > 5])
    E.to_pickle('/tmp/ws3/db_ev.pkl')


if __name__ == '__main__':
    assert S.CG3; main()
