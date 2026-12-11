"""OW (HYPOTHESES.md 11.12.2026): OI вимито біля мінімуму → памп? ST_SUP=cg3 python3 research/ow_run.py"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
import st_lib as S, dx_run as DX

VAR = [(30, 0.70), (30, 0.50), (90, 0.70), (90, 0.50)]
FE = [('oiusd', 'OI, $'), ('cap', 'капіталізація, $'), ('om', 'OI / капіталізація'), ('oirel', 'OI / максимум (наскільки вимито)'), ('doi72', 'OI за 72 год'), ('crowd', 'лонг/шорт рахунків'), ('toppos', 'топ-трейдери (позиції)'),
      ('topacc', 'топ-трейдери (рахунки)'), ('fund7', 'фандинг за 7 діб, %'), ('snet7', 'чисті покупки на споті, 7 діб'), ('fnet7', "чисті покупки на ф'ючерсі, 7 діб"), ('dd90', 'від максимуму 90 діб'), ('rng7', 'розмах ціни за 7 діб')]
ACC = ('f168', 'f336', 'p30', 'p50', 'd20')


def tweek(v, t):
    g = pd.DataFrame({'v': v - v.mean(), 'w': t // 168}).groupby('w').v.sum().values
    return v.mean() / max(np.sqrt((g ** 2).sum()) / len(v), 1e-12)


def tdiff(r, t, a, b):
    u = np.zeros(len(r)); u[a] = -(r[a] - r[a].mean()) / a.sum(); u[b] = (r[b] - r[b].mean()) / b.sum(); U = pd.Series(u).groupby(t // 168).sum().values
    return (r[b].mean() - r[a].mean()) / max(np.sqrt((U ** 2).sum()), 1e-12)


def build():
    if os.path.exists('/tmp/ws3/ow_ev.pkl'):
        return pd.read_pickle('/tmp/ws3/ow_ev.pkl'), pd.read_pickle('/tmp/ws3/ow_pump.pkl')
    names = S.all_names(); SUP = S.supply_hist(); rows = []; acc = {k: [] for k in ACC}; pumps = []
    for s in names:
        df = S.load_st(s); df = df.loc[:df.c.last_valid_index()]
        if len(df) < 1500:
            continue
        h, l, c = (df[q].values.astype(np.float64) for q in ('h', 'l', 'c')); t0 = int(df.index[0]); n = len(c); P = np.cumsum(np.nan_to_num(df.fr.values.astype(np.float64))); g = np.arange(t0, t0 + n)
        cs = pd.Series(c); ls = pd.Series(np.where(l > 0, l, np.nan)); hs = pd.Series(h); oi = pd.Series(np.where(df.oi.values > 0, df.oi.values, np.nan))
        f168 = np.full(n, np.nan); f168[:n - 168] = c[168:] / c[:n - 168] - 1; f336 = np.full(n, np.nan); f336[:n - 336] = c[336:] / c[:n - 336] - 1
        mx = hs[::-1].rolling(336, min_periods=200).max()[::-1].shift(-1).values / c - 1; mn = ls[::-1].rolling(336, min_periods=200).min()[::-1].shift(-1).values / c - 1
        for k, v in (('f168', f168), ('f336', f336), ('p30', (mx >= .3) + 0 * mx), ('p50', (mx >= .5) + 0 * mx), ('d20', (mn <= -.2) + 0 * mn)):
            ok = np.isfinite(v); acc[k].append(pd.Series(v[ok].astype(np.float32), index=g[ok]))
        sup = SUP.get(s); day = g // 24; cap = (sup.reindex(day - 1).ffill(limit=3).values * c) if sup is not None and len(sup) else np.full(n, np.nan)
        X = {'oiusd': oi.values * c, 'cap': cap, 'om': oi.values * c / cap, 'doi72': (oi / oi.shift(72) - 1).values, 'crowd': df.crowd.values, 'toppos': df.toppos.values, 'topacc': df.topacc.values,
             'fund7': df.fr.fillna(0).rolling(168, min_periods=24).sum().values * 100, 'snet7': (df.snet.rolling(168, min_periods=72).sum() / df.sqv.rolling(168, min_periods=72).sum().where(lambda z: z > 0)).values,
             'fnet7': (df.fnet.rolling(168, min_periods=72).sum() / df.qv.rolling(168, min_periods=72).sum().where(lambda z: z > 0)).values,
             'dd90': (cs / hs.rolling(2160, min_periods=720).max() - 1).values, 'rng7': (hs.rolling(168, min_periods=100).max() / ls.rolling(168, min_periods=100).min() - 1).values}
        r72 = (cs.shift(-72) / cs - 1).values                                    # для зворотного погляду: сплеск +50% за наступні 72 год
        for N, k in VAR:
            w = N * 24; lowN = ls.rolling(w, min_periods=int(w * .8)).min(); oimax = oi.rolling(w, min_periods=int(w * .8)).max(); rel = (oi / oimax).values
            st = ((cs <= 1.15 * lowN) & (oi <= k * oimax)).values; prev = pd.Series(st.astype(float)).shift(1).rolling(24, min_periods=24).max().values
            last = -10 ** 9
            for t in np.flatnonzero(st & (prev == 0)):
                if t - last < 168 or t + 2 >= n:
                    continue
                last = t; ra, _ = DX.dyn(h, l, c, P, t, 1, 0.20, 0.50, 336, 0, 0, 0, S.COST, S.SLIP, False); rb, _ = DX.dyn(h, l, c, P, t, 1, 0.30, 1.00, 720, 0, 0, 0, S.COST, S.SLIP, False)
                rows.append((N, k, s, t0 + t, f168[t], f336[t], mx[t], mn[t], ra, rb, rel[t]) + tuple(X[q][t] for q, _ in FE if q != 'oirel'))
        if N == 90:                                                                # зворотний погляд (раз на монету): старт сплеску +50% за 72 год і стан перед ним
            low30 = ls.rolling(720, min_periods=576).min().values; om30 = oi.rolling(720, min_periods=576).max().values; lastp = -10 ** 9
            near = c <= 1.15 * low30; wash = oi.values <= 0.7 * om30; okh = np.isfinite(low30) & np.isfinite(om30) & np.isfinite(r72)
            for t in np.flatnonzero(okh & (r72 >= 0.5)):
                if t - lastp >= 168:
                    lastp = t; pumps.append((s, t0 + t, bool(near[t]), bool(wash[t]), X['doi72'][t], X['oiusd'][t], X['om'][t]))
            pumps.append((s, -1, float(np.mean(near[okh])), float(np.mean(wash[okh])), float(np.mean((near & wash)[okh])), float(okh.sum()), np.nan))
    E = pd.DataFrame(rows, columns=['N', 'k', 's', 't', 'f168', 'f336', 'mx', 'mn', 'ra', 'rb', 'oirel'] + [q for q, _ in FE if q != 'oirel'])
    M = {k: pd.concat(v).groupby(level=0).mean() for k, v in acc.items()}
    for k in ('f168', 'f336'):
        E['x' + k[1:]] = E[k] - M[k].reindex(E.t.values).values
    for k in ('p30', 'p50', 'd20'):
        E['c' + k] = M[k].reindex(E.t.values).values
    E['te'] = E.t >= S.T_L; PU = pd.DataFrame(pumps, columns=['s', 't', 'near', 'wash', 'a', 'b', 'c']); E.to_pickle('/tmp/ws3/ow_ev.pkl'); PU.to_pickle('/tmp/ws3/ow_pump.pkl'); return E, PU


def line(lab, g):
    if len(g) < 30:
        return '  %-34s n %4d — мало' % (lab, len(g))
    o = '  %-34s n %4d | ' % (lab, len(g))
    for k, nm in (('x168', '7 діб'), ('x336', '14 діб')):
        v = g[k].dropna(); o += '%s %+.2f%% (t %+.1f) | ' % (nm, v.mean() * 100, tweek(v.values, g.loc[v.index, 't'].values))
    return o + 'памп +30%%: %.0f%% (звич. %.0f%%), +50%%: %.0f%% (звич. %.0f%%) | падіння 20%%+: %.0f%% (звич. %.0f%%) | угода А %+.2f%%, Б %+.2f%%' % (
        (g.mx >= .3).mean() * 100, g.cp30.mean() * 100, (g.mx >= .5).mean() * 100, g.cp50.mean() * 100, (g.mn <= -.2).mean() * 100, g.cd20.mean() * 100, g.ra.mean() * 100, g.rb.mean() * 100)


def main():
    E, PU = build()
    for N, k in VAR:
        g = E[(E.N == N) & (E.k == k)]; a, b = g[~g.te], g[g.te]
        print('\nВаріант: біля мінімуму %d діб, OI впав на %d%%+ від максимуму — %d подій, %d монет' % (N, (1 - k) * 100, len(g), g.s.nunique())); print(line('навчання', a)); print(line('останній рік', b)); print(line('разом', g))
        va, vb = a.x336.dropna(), b.x336.dropna()
        ok = len(g) >= 300 and len(va) > 30 and len(vb) > 30 and va.mean() >= 0.02 and tweek(va.values, a.loc[va.index, 't'].values) >= 3 and vb.mean() > 0 and tweek(vb.values, b.loc[vb.index, 't'].values) >= 2 and (
            (a.ra.mean() >= .01 and b.ra.mean() >= .01) or (a.rb.mean() >= .01 and b.rb.mean() >= .01))
        print('  Критерій:', 'ЗАРАХОВАНО' if ok else 'не пройдено')
    g = E[(E.N == 30) & (E.k == 0.70)].reset_index(drop=True); te = g.te.values; t = g.t.values; r = g.x336.values; p30 = (g.mx.values >= .3).astype(float); hits = []
    print('\nФільтри на варіанті 30 діб / −30%% (%d подій): надлишок за 14 діб, навчання / останній рік; у дужках — частка пампів +30%%' % len(g))
    for q, nm in FE:
        x = g[q].values; ok = np.isfinite(x) & np.isfinite(r)
        if (ok & ~te).sum() < 90 or (ok & te).sum() < 90:
            print('  %-36s мало даних' % nm); continue
        q1, q2 = np.quantile(x[ok & ~te], [1 / 3, 2 / 3]); a = ok & (x <= q1); b = ok & (x >= q2); m = lambda mk: r[mk].mean() * 100; pp = lambda mk: p30[mk].mean() * 100
        d1 = m(b & ~te) - m(a & ~te); d2 = m(b & te) - m(a & te); tt = tdiff(r, t, a, b); best = b if m(b) > m(a) else a; hit = d1 * d2 > 0 and abs(tt) >= 3 and m(best & ~te) >= 2 and m(best & te) >= 2
        print('  %-36s низ (<= %.3g): %+5.1f / %+5.1f%% (пампів %2.0f%%, n %d / %d) | верх (>= %.3g): %+5.1f / %+5.1f%% (пампів %2.0f%%, n %d / %d) | t %+.1f%s' % (
            nm, q1, m(a & ~te), m(a & te), pp(a), (a & ~te).sum(), (a & te).sum(), q2, m(b & ~te), m(b & te), pp(b), (b & ~te).sum(), (b & te).sum(), tt, '  ← ЗАРАХОВАНО' if hit else ''))
        if hit:
            hits.append(nm)
    print('Зараховано фільтрів:', hits or 'нічого')
    ev = PU[PU.t >= 0]; base = PU[PU.t < 0]; w = base.b.values; bn, bw, bb = (np.average(base[q].values.astype(float), weights=w) for q in ('near', 'wash', 'a'))
    print('\nЗворотний погляд: %d сплесків +50%% за 72 год. Перед сплеском: ціна біля мінімуму 30 діб — %.0f%% (у звичайну годину %.0f%%); OI вимито на 30%%+ — %.0f%% (звичайно %.0f%%); і те, і те — %.0f%% (звичайно %.0f%%)' % (
        len(ev), ev.near.mean() * 100, bn * 100, ev.wash.mean() * 100, bw * 100, (ev.near.astype(bool) & ev.wash.astype(bool)).mean() * 100, bb * 100))
    print('  OI за 72 год перед сплеском: медіана %+.1f%%; частка, де OI не ріс (<= +5%%): %.0f%%; OI перед сплеском: медіана $%.1f млн; OI/кап. медіана %.2f' % (ev.a.median() * 100, (ev.a <= .05).mean() * 100, ev.b.median() / 1e6, ev.c.median()))


if __name__ == '__main__':
    assert S.CG3; main()
