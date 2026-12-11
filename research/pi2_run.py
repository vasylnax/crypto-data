"""PI2 (HYPOTHESES.md 11.12.2026): підтвердження «OI вгору + ціна вгору → лонг» на 12.2025–05.2026 (bt-pi2a → /tmp/pi2a) і виходи на хвилинних шляхах (bt-pi2b → /tmp/pi2b)."""
import glob
import numpy as np, pandas as pd

COST = 0.0012; T_TEST = int(pd.Timestamp('2026-10-01').timestamp() // 60)


def tday(v, day):
    g = pd.DataFrame({'v': v - v.mean(), 'd': day}).groupby('d').v.sum().values
    return v.mean() / max(np.sqrt((g ** 2).sum()) / len(v), 1e-12)


def load(tag):
    E = pd.concat(pd.read_csv(f) for f in sorted(glob.glob('/tmp/pi%s/ev_*.csv' % tag))).reset_index(drop=True); E['day'] = E.t // 1440
    Z = [np.load(f) for f in sorted(glob.glob('/tmp/pi%s/paths_*.npz' % tag))]; P = {(s, int(t)): k for k, (s, t) in enumerate(zip(np.concatenate([z['s'] for z in Z]), np.concatenate([z['t'] for z in Z])))}
    return E, np.concatenate([z['w'] for z in Z]), P


def confirm(E, m, side, hzs, lab):
    g = E[(E.kind == 'O') & m]; C = E[E.kind == 'C']; print('\n%s: %d подій, %d монет, %d днів' % (lab, len(g), g.s.nunique(), g.day.nunique())); res = []
    for h in hzs:
        v = side * g[h].values; net = v.mean() - COST; t = tday(v - COST, g.day.values); med = np.median(v); cut = np.quantile(v, 0.95); wo = v[v < cut].mean() - COST
        ok = len(g) >= 300 and net >= 0.0015 and t >= 2 and med > 0 and wo > 0; res.append(ok)
        print('  %3s хв: до витрат %+.2f%% (контроль %+.3f%%) | після 0.12%%: %+.2f%% (t %.1f) | після 0.30%%: %+.2f%% | медіана %+.2f%% | плюсових %.0f%% | без 5%% найкращих після витрат %+.2f%% | %s' % (
            h[1:], v.mean() * 100, side * C[h].mean() * 100, net * 100, t, (v.mean() - 0.003) * 100, med * 100, (v > 0).mean() * 100, wo * 100, 'ПІДТВЕРДЖЕНО' if ok else 'ні'))
    mon = pd.to_datetime(g.t * 60, unit='s').dt.strftime('%Y-%m'); print('  по місяцях, 15 хв: ' + ' | '.join('%s: %+.2f%% (%d)' % (k, side * x.mean() * 100, len(x)) for k, x in g.groupby(mon).f15))
    return res


def sim(W, hold, stop, trail):
    n = len(W); r = np.full(n, np.nan); dur = np.full(n, hold + 1.0)
    for k in range(n):
        w = W[k]; peak = 0.0; out = None
        for m in range(hold + 1):
            hi, lo = w[m, 0], w[m, 1]
            if not np.isfinite(lo):
                continue
            lvl = -9.0
            if stop:
                lvl = -stop
            if trail:
                lvl = max(lvl, (1 + peak) * (1 - trail) - 1)
            if lo <= lvl:
                out = lvl - 0.001; dur[k] = m + 1; break
            if hi > peak:
                peak = hi
        if out is None:
            cc = w[:hold + 1, 2]; cc = cc[np.isfinite(cc)]; out = cc[-1] if len(cc) else np.nan
        r[k] = out - COST
    return r, dur


def exits(sets):
    V = [(h, s, t) for h in (5, 15, 60, 240) for s in (0, 0.015, 0.03, 0.05) for t in (0, 0.02, 0.04)]; R = {}
    for nm, (W, day) in sets.items():
        R[nm] = {v: sim(W, *v) for v in V}
    tr = R['06–09.2026']; day = sets['06–09.2026'][1]; cand = [(tr[v][0].mean(), v) for v in V if tday(tr[v][0], day) >= 3]; best = max(cand)[1]; base = (15, 0, 0)
    name = lambda v: 'тримати %d хв, %s, %s' % (v[0], 'стоп %.1f%%' % (v[1] * 100) if v[1] else 'без стопа', 'трейлінг %d%%' % (v[2] * 100) if v[2] else 'без трейлінгу')
    print('\nВ. Виходи (після витрат 0.12%%, на угоду): %d подій навчання, %d перевірка, %d старий період' % tuple(len(sets[k][0]) for k in sets))
    print('  %-52s' % 'вихід' + ''.join('%26s' % k for k in sets) + '   гірша угода (старий період)')
    for v in sorted(V, key=lambda v: -tr[v][0].mean())[:12] + [base]:
        print('  %-52s' % name(v) + ''.join('%14s %+.2f%% (%.0f хв)' % ('', R[k][v][0].mean() * 100, R[k][v][1].mean()) for k in sets) + '   %+.1f%%' % (np.nanmin(R['12.2025–05.2026'][v][0]) * 100) + ('  ← обраний' if v == best else '  ← база' if v == base else ''))
    ok = all(R[k][best][0].mean() >= R[k][base][0].mean() for k in ('10–11.2026', '12.2025–05.2026')); print('  Обраний на навчанні: %s → %s' % (name(best), 'ЗАРАХОВАНО (не гірший за «тримати 15 хв» на обох інших періодах)' if ok else 'не зараховано'))
    print('  Стопи описово (тримати 60 хв): ' + ' | '.join('%s: %s' % (name((60, s, 0)).split(', ')[1], ' / '.join('%+.2f%%' % (R[k][(60, s, 0)][0].mean() * 100) for k in sets)) for s in (0, 0.015, 0.03, 0.05)))
    for k in sets:
        r = R[k][best][0]; print('  %s, обраний вихід: плюсових %.0f%%, медіана %+.2f%%, гірші 5%% від %+.1f%%, найгірша %+.1f%%' % (k, (r > 0).mean() * 100, np.nanmedian(r) * 100, np.nanquantile(r, 0.05) * 100, np.nanmin(r) * 100))


def main():
    Ea, Wa, Pa = load('2a'); Eb, Wb, Pb = load('2b')
    confirm(Ea, (Ea.d > 0) & (Ea.r5 > 0), 1, ('f5', 'f15', 'f60'), 'А. Підтвердження на 12.2025–05.2026: OI вгору >= 3% і ціна вгору → ЛОНГ')
    confirm(Ea, (Ea.d < 0) & (Ea.r5 < 0), -1, ('f5', 'f15'), 'Б. 12.2025–05.2026: OI вниз >= 3% і ціна вниз → ШОРТ')
    sets = {}
    for nm, E, W, P, m in (('06–09.2026', Eb, Wb, Pb, Eb.t < T_TEST), ('10–11.2026', Eb, Wb, Pb, Eb.t >= T_TEST), ('12.2025–05.2026', Ea, Wa, Pa, Ea.t > 0)):
        g = E[(E.kind == 'O') & (E.d > 0) & (E.r5 > 0) & m]; ks = [P.get((s, int(t))) for s, t in zip(g.s, g.t)]; keep = [k is not None for k in ks]; sets[nm] = (W[[k for k in ks if k is not None]], g.day.values[keep])
    exits(sets)


if __name__ == '__main__':
    main()
