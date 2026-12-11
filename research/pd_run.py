"""PD (HYPOTHESES.md 11.12.2026): сплеск і повне повернення, OI лишився, натовп у шортах — що далі. ST_SUP=cg3 python3 research/pd_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
from numba import njit
import st_lib as S, dx_run as DX

FE = [('oig', 'ріст OI на сплеску'), ('resid', 'залишок OI проти бази'), ('crowd', 'лонг/шорт рахунків зараз'), ('dcrowd', 'лонг/шорт рахунків проти бази'), ('toppos', 'топ-трейдери (позиції) зараз'), ('dtop', 'топ-трейдери проти бази'),
      ('fund24', 'фандинг за 24 год, %'), ('pump', 'розмір сплеску'), ('hrs', 'годин від піку до повернення'), ('below', 'ціна проти бази')]


@njit(cache=True)
def find(h, c, oi):
    n = len(c); out = []; last = -10 ** 9
    for t in range(200, n):
        if t - last < 72 or not (c[t] > 0) or not (c[t - 1] > 0):
            continue
        p = -1; hm = 0.0
        for j in range(t - 72, t):
            if h[j] > hm:
                hm = h[j]; p = j
        if p < 60:
            continue
        b = -1; cm = 1e300
        for j in range(p - 48, p - 5):
            if c[j] > 0 and c[j] < cm:
                cm = c[j]; b = j
        if b < 0 or hm / cm - 1 < 0.25 or not (c[t] <= cm * 1.05) or not (c[t - 1] > cm * 1.05):
            continue
        if not (oi[b] > 0) or not (oi[t] > 0):
            continue
        om = 0.0
        for j in range(b, t + 1):
            if oi[j] > om:
                om = oi[j]
        out.append((t, b, p, hm / cm - 1, om / oi[b] - 1, oi[t] / oi[b] - 1, c[t] / cm - 1)); last = t
    return out


def tweek(v, t):
    g = pd.DataFrame({'v': v - v.mean(), 'w': t // 168}).groupby('w').v.sum().values
    return v.mean() / max(np.sqrt((g ** 2).sum()) / len(v), 1e-12)


def tdiff2(r, t, a, b):
    u = np.zeros(len(r)); u[a] = -(r[a] - r[a].mean()) / a.sum(); u[b] = (r[b] - r[b].mean()) / b.sum(); U = pd.Series(u).groupby(t // 168).sum().values
    return (r[b].mean() - r[a].mean()) / max(np.sqrt((U ** 2).sum()), 1e-12)


def build():
    if os.path.exists('/tmp/ws3/pd_ev.pkl'):
        return pd.read_pickle('/tmp/ws3/pd_ev.pkl')
    rows = []; acc = {k: [] for k in ('f24', 'f72', 'f168', 'u20', 'd20')}
    for s in S.all_names():
        df = S.load_st(s); df = df.loc[:df.c.last_valid_index()]
        if len(df) < 1500:
            continue
        h, l, c = (df[q].values.astype(np.float64) for q in ('h', 'l', 'c')); oi = np.where(df.oi.values > 0, df.oi.values, np.nan).astype(np.float64); t0 = int(df.index[0]); n = len(c); g = np.arange(t0, t0 + n)
        P = np.cumsum(np.nan_to_num(df.fr.values.astype(np.float64))); cr = df.crowd.values; tp = df.toppos.values; f24 = df.fr.fillna(0).rolling(24, min_periods=1).sum().values * 100
        F = {}
        for hz in (24, 72, 168):
            f = np.full(n, np.nan); f[:n - hz] = c[hz:] / c[:n - hz] - 1; F[hz] = f
        mx = pd.Series(h)[::-1].rolling(72, min_periods=48).max()[::-1].shift(-1).values / c - 1; mn = pd.Series(np.where(l > 0, l, np.nan))[::-1].rolling(72, min_periods=48).min()[::-1].shift(-1).values / c - 1
        for k, v in (('f24', F[24]), ('f72', F[72]), ('f168', F[168]), ('u20', (mx >= .2) + 0 * mx), ('d20', (mn <= -.2) + 0 * mn)):
            ok = np.isfinite(v); acc[k].append(pd.Series(v[ok].astype(np.float32), index=g[ok]))
        for (t, b, p, pump, oig, resid, below) in find(h, c, oi):
            rl, _ = DX.dyn(h, l, c, P, t, 1, 0.20, 0.30, 168, 0, 0, 0, S.COST, S.SLIP, False); rs, _ = DX.dyn(h, l, c, P, t, -1, 0.20, 0.30, 168, 0, 0, 0, S.COST, S.SLIP, False)
            rows.append((s, t0 + t, F[24][t], F[72][t], F[168][t], mx[t], mn[t], rl, rs, oig, resid, cr[t], cr[t] / cr[b] - 1 if cr[b] > 0 else np.nan, tp[t], tp[t] / tp[b] - 1 if tp[b] > 0 else np.nan, f24[t], pump, t - p, below))
    E = pd.DataFrame(rows, columns=['s', 't', 'f24', 'f72', 'f168', 'mx', 'mn', 'rl', 'rs'] + [q for q, _ in FE]); M = {k: pd.concat(v).groupby(level=0).mean() for k, v in acc.items()}
    for k in ('f24', 'f72', 'f168'):
        E['x' + k[1:]] = E[k] - M[k].reindex(E.t.values).values
    E['cu'] = M['u20'].reindex(E.t.values).values; E['cd'] = M['d20'].reindex(E.t.values).values; E['te'] = E.t >= S.T_L; E.to_pickle('/tmp/ws3/pd_ev.pkl'); return E


def line(lab, g):
    if len(g) < 25:
        return '  %-58s n %4d — мало' % (lab, len(g))
    o = '  %-58s n %4d | ' % (lab, len(g))
    for k, nm in (('x24', '24 год'), ('x72', '72 год'), ('x168', '7 діб')):
        v = g[k].dropna(); o += '%s %+.2f%% (t %+.1f) | ' % (nm, v.mean() * 100, tweek(v.values, g.loc[v.index, 't'].values))
    return o + 'ріст 20%%+ за 72 год: %.0f%% (звич. %.0f%%) | падіння 20%%+: %.0f%% (звич. %.0f%%) | лонг %+.2f%%, шорт %+.2f%%' % ((g.mx >= .2).mean() * 100, g.cu.mean() * 100, (g.mn <= -.2).mean() * 100, g.cd.mean() * 100, g.rl.mean() * 100, g.rs.mean() * 100)


def main():
    E = build(); print('подій (сплеск >= 25%% і повне повернення): %d, монет %d (навчання %d, останній рік %d); медіани: сплеск +%.0f%%, ріст OI на сплеску %+.0f%%, залишок OI %+.0f%%, годин від піку %d, лонг/шорт рахунків %.2f' % (
        len(E), E.s.nunique(), (~E.te).sum(), E.te.sum(), E.pump.median() * 100, E.oig.median() * 100, E.resid.median() * 100, E.hrs.median(), E.crowd.median()))
    A = E.oig >= .30; B = E.resid >= .10; C = E.crowd < 1; main_ = A & B & C
    print(line('усі повернення після сплеску', E)); print(line('OI на сплеску виріс на 30%+', E[A])); print(line('OI на сплеску майже не ріс (< 10%)', E[E.oig < .10]))
    print(line('OI виріс 30%+ і залишок >= +10% (не вимили)', E[A & B])); print(line('OI виріс 30%+, але вимили назад (залишок <= 0)', E[A & (E.resid <= 0)]))
    print(line('ГОЛОВНА: OI виріс, не вимили, натовп у шортах (< 1)', E[main_])); print(line('  навчання', E[main_ & ~E.te])); print(line('  останній рік', E[main_ & E.te]))
    print(line('OI виріс, не вимили, натовп у лонгах (>= 1)', E[A & B & ~C])); print(line('OI виріс, не вимили, натовп сильно в лонгах (>= 2)', E[A & B & (E.crowd >= 2)]))
    print(line('будь-яке повернення, натовп у шортах (< 1)', E[C])); print(line('OI виріс, не вимили, шорти, фандинг від\'ємний', E[main_ & (E.fund24 < 0)])); print(line('OI виріс, не вимили, шорти, топ-трейдери скоротили лонг', E[main_ & (E.dtop < 0)]))
    g = E[main_]; a, b = g[~g.te], g[g.te]; ok = False
    if len(g) >= 100 and len(a) >= 25 and len(b) >= 25:
        va, vb = a.x72.dropna(), b.x72.dropna(); dr = 1 if va.mean() > 0 else -1; tr = (a.rl.mean(), b.rl.mean()) if dr > 0 else (a.rs.mean(), b.rs.mean())
        ok = abs(va.mean()) >= .015 and dr * tweek(va.values, a.loc[va.index, 't'].values) >= 3 and dr * vb.mean() > 0 and dr * tweek(vb.values, b.loc[vb.index, 't'].values) >= 2 and min(tr) >= .01
    print('Критерій головної клітинки:', 'ЗАРАХОВАНО' if ok else 'НЕ ПРОЙДЕНО')
    g = E[A].reset_index(drop=True); te = g.te.values; t = g.t.values; r = g.x72.values; hits = []
    print('\nФільтри на подіях із ростом OI >= 30%% (%d): надлишок за 72 год, навчання / останній рік; у дужках 7 діб разом' % len(g))
    for q, nm in FE:
        x = g[q].values; ok = np.isfinite(x) & np.isfinite(r)
        if (ok & ~te).sum() < 90 or (ok & te).sum() < 90:
            print('  %-36s мало даних' % nm); continue
        q1, q2 = np.quantile(x[ok & ~te], [1 / 3, 2 / 3]); lo = ok & (x <= q1); hi = ok & (x >= q2); m = lambda mk, v=r: np.nanmean(v[mk]) * 100
        d1 = m(hi & ~te) - m(lo & ~te); d2 = m(hi & te) - m(lo & te); tt = tdiff2(r, t, lo, hi); hit = d1 * d2 > 0 and abs(tt) >= 3
        print('  %-36s низ (<= %.3g): %+5.1f / %+5.1f%% (7 діб %+5.1f; n %d / %d) | верх (>= %.3g): %+5.1f / %+5.1f%% (7 діб %+5.1f; n %d / %d) | t %+.1f%s' % (
            nm, q1, m(lo & ~te), m(lo & te), m(lo, g.x168.values), (lo & ~te).sum(), (lo & te).sum(), q2, m(hi & ~te), m(hi & te), m(hi, g.x168.values), (hi & ~te).sum(), (hi & te).sum(), tt, '  ← ЗАРАХОВАНО' if hit else ''))
        if hit:
            hits.append(nm)
    print('Зараховано фільтрів:', hits or 'нічого')


if __name__ == '__main__':
    assert S.CG3; main()
