"""RR-2 (HYPOTHESES.md 11.12.2026): аудит лонгу L1 на зшитих даних. Потрібен /tmp/ws2/h*.npz (research/ws2_build.py)."""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
from numba import njit
import st_lib as S

D = lambda y, m, d: int(pd.Timestamp(y, m, d).timestamp()) // 3600
PER = [('U0 січ–жовт 2024 (нове, кап. наближена)', D(2023, 11, 1), D(2024, 11, 1)), ('U1 лист 2024–4 січ 2025 (нове, кап. наближена)', D(2024, 11, 1), D(2025, 1, 5)),
       ('П1 2025 (бачений, кап. наближена)', D(2025, 1, 5), D(2025, 11, 1)), ('U2 лист 2025–4 січ 2026 (нове)', D(2025, 11, 1), D(2026, 1, 5)),
       ('П2 січ–чер 2026 (бачений)', D(2026, 1, 5), D(2026, 6, 14)), ('П3 чер–лист 2026 (бачений)', D(2026, 6, 14), D(2027, 1, 1))]
NEWP = (0, 1, 3)
EXN = ['30/100/14 діб', '30/100/30 діб', '30/200/14 діб', '30/200/30 діб']
TH = dict(om=0.2, lo=0.865, mp=0.895, lr=0.39)


def load():
    Z = [np.load(os.environ.get('WS2_OUT', '/tmp/ws2') + '/h%d.npz' % k) for k in (0, 1)]
    X = {k: np.concatenate([z[k] for z in Z]) for k in Z[0].files if k not in ('M', 'O', 'bs_all', 'bn_all', 'bs_cap', 'bn_cap', 'T0')}
    M = np.concatenate([z['M'] for z in Z]); O = np.concatenate([z['O'] for z in Z]); o = np.lexsort((M[:, 1], M[:, 0]))
    H = pd.DataFrame({k: v[o] for k, v in X.items()}); H['ci'] = M[o, 0]; H['t'] = M[o, 1]
    for e in range(4):
        H['o%d' % e] = O[o, e]
    T0 = int(Z[0]['T0']); bs = Z[0]['bs_cap'] + Z[1]['bs_cap']; bn = Z[0]['bn_cap'] + Z[1]['bn_cap']
    with np.errstate(all='ignore'):
        B = bs / bn
    for e in range(4):
        H['x%d' % e] = H['o%d' % e].values - B[H.t.values - T0, e]
    H['per'] = -1
    for k, (_, a, b) in enumerate(PER):
        H.loc[(H.t >= a) & (H.t < b), 'per'] = k
    return H


def mask(H, om=None, lo=None, mp=None, lr=None, use=('om', 'lo', 'mp', 'lr')):
    om = TH['om'] if om is None else om; lo = TH['lo'] if lo is None else lo; mp = TH['mp'] if mp is None else mp; lr = TH['lr'] if lr is None else lr
    m = np.ones(len(H), bool)
    if 'om' in use:
        m &= np.nan_to_num(H.om.values) >= om
    if 'lo' in use:
        m &= np.nan_to_num(H.lo90b.values, nan=-9) >= lo
    if 'mp' in use:
        m &= np.nan_to_num(H.maxpump90.values, nan=9e9) <= mp
    if 'lr' in use:
        m &= np.nan_to_num(H.lr.values, nan=-9) > lr
    return m


def ev_bot(H, m):
    """Як у боті: усі умови разом у цю годину; по монеті не частіше 7 діб."""
    idx = np.flatnonzero(m); return H.iloc[S.dedup_rows(H.ci.values, H.t.values, idx, 168)]


def ev_res(H, m_other, om=0.2):
    """Як у дослідженні (omh_run): подія — перша година OI/кап >= порогу в 7-денному блоці; решта умов перевіряється лише в цю годину."""
    idx = np.flatnonzero(np.nan_to_num(H.om.values) >= om); idx = S.dedup_rows(H.ci.values, H.t.values, idx, 168)
    return H.iloc[idx[m_other[idx]]]


def boot(v, t, n=3000, seed=1):
    v = np.asarray(v, float); wk = np.asarray(t) // 168; u, inv = np.unique(wk, return_inverse=True)
    if len(u) < 3:
        return np.nan, np.nan
    s = np.bincount(inv, weights=v); c = np.bincount(inv).astype(float); rng = np.random.default_rng(seed)
    k = rng.integers(0, len(u), (n, len(u))); m = s[k].sum(1) / c[k].sum(1)
    return float(np.percentile(m, 5)), float(np.percentile(m, 95))


def line(lab, E, col='o1', xcol=None, top=5):
    v = E[col].dropna()
    if not len(v):
        return '  %-46s 0 угод' % lab
    E = E.loc[v.index]; xcol = xcol or ('x' + col[1:]); x = E[xcol]
    lo, hi = boot(v.values, E.t.values)
    wt = v.sort_values().iloc[:-top].mean() * 100 if len(v) > top else float('nan')
    return ('  %-46s %4d угод %+6.2f%% на угоду [90%%: %+.1f…%+.1f] | без %d найкращих %+6.2f%% | плюсових %2.0f%% | стопів %2.0f%% | надлишок над «лонг будь-чого» %+6.2f в.п. (t %.1f)'
            % (lab, len(v), v.mean() * 100, lo * 100, hi * 100, top, wt, (v > 0).mean() * 100, (v <= -0.30).mean() * 100, x.mean() * 100, S.tweek(x.values, E.t.values)))


def by_per(E, col='o1'):
    out = []
    for k, (nm, _, _) in enumerate(PER):
        e = E[E.per == k]; v = e[col].dropna()
        out.append('%s: %d угод %+.1f%%' % (nm.split(' (')[0], len(v), v.mean() * 100) if len(v) else '%s: 0' % nm.split(' (')[0])
    return ' | '.join(out)


# ---------- інструменти виходу ----------
@njit(cache=True)
def tool(h, l, c, P, i, stop, tp, trail, be, pt, pt_trail, tcut, hold, COST, SLIP, tail):
    """Лонг із входом за c[i]. Повертає (результат на повну суму, година виходу). У годині: стоп → частковий тейк → тейк → оновлення рівнів → перевірка закриття."""
    e = c[i]; N = len(c)
    if not (e > 0):
        return np.nan, -1
    if i + hold + 1 >= N:
        if not tail or i + 2 >= N:
            return np.nan, -1
        hold = N - 1 - i
    lvl = e * (1 - stop); peak = e; size = 1.0; real = 0.0; fund = 0.0; jp = i + 1; tr = trail; jx = -1
    for j in range(i + 1, i + hold + 1):
        hj = h[j]; lj = l[j]; cj = c[j]
        if not (hj > 0) or not (lj > 0):
            continue
        if lj <= lvl:
            real += size * (lvl / e - 1 - SLIP); jx = j; break
        if pt > 0 and size == 1.0 and hj >= e * (1 + pt):
            real += 0.5 * pt; fund += 1.0 * (P[j] - P[jp]); jp = j; size = 0.5
            if pt_trail > 0:
                tr = pt_trail
        if hj >= e * (1 + tp):
            real += size * tp; jx = j; break
        if hj > peak:
            peak = hj
        if be > 0 and peak >= e * (1 + be) and lvl < e:
            lvl = e
        if tr > 0 and peak * (1 - tr) > lvl:
            lvl = peak * (1 - tr)
        if cj > 0 and cj <= lvl:
            real += size * (cj / e - 1 - SLIP); jx = j; break
        if tcut > 0 and j == i + tcut and cj > 0 and cj < e:
            real += size * (cj / e - 1); jx = j; break
    if jx < 0:
        q = i + hold
        while q > i and not (c[q] > 0):
            q -= 1
        if q == i:
            return np.nan, -1
        real += size * (c[q] / e - 1); jx = i + hold; fund += size * (P[min(jx + 1, N - 1)] - P[jp])
    else:
        fund += size * (P[jx] - P[jp])
    return real - COST - fund, jx


TOOLS = [('база: стоп 30 / тейк 100%', (0.30, 1.0, 0, 0, 0, 0, 0)), ('стоп 20 / тейк 100%', (0.20, 1.0, 0, 0, 0, 0, 0)), ('стоп 40 / тейк 100%', (0.40, 1.0, 0, 0, 0, 0, 0)),
         ('трейлінг 20% (старт. стоп 30), без тейка', (0.30, 1e9, 0.20, 0, 0, 0, 0)), ('трейлінг 30%, без тейка', (0.30, 1e9, 0.30, 0, 0, 0, 0)),
         ('трейлінг 40% (старт. стоп 30), без тейка', (0.30, 1e9, 0.40, 0, 0, 0, 0)), ('трейлінг 50% (старт. стоп 30), без тейка', (0.30, 1e9, 0.50, 0, 0, 0, 0)),
         ('беззбиток після +20%, тейк 100%', (0.30, 1.0, 0, 0.20, 0, 0, 0)), ('беззбиток після +30%, тейк 100%', (0.30, 1.0, 0, 0.30, 0, 0, 0)), ('беззбиток після +50%, тейк 100%', (0.30, 1.0, 0, 0.50, 0, 0, 0)),
         ('половина на +50%, решта трейлінг 30%', (0.30, 1e9, 0, 0, 0.5, 0.30, 0)), ('половина на +50%, решта трейлінг 40%', (0.30, 1e9, 0, 0, 0.5, 0.40, 0)),
         ('половина на +50%, решта до 30 діб', (0.30, 1e9, 0, 0, 0.5, 0, 0)), ('половина на +100%, решта трейлінг 30%', (0.30, 1e9, 0, 0, 1.0, 0.30, 0)),
         ('половина на +100%, решта трейлінг 40%', (0.30, 1e9, 0, 0, 1.0, 0.40, 0)), ('половина на +100%, решта до 30 діб', (0.30, 1e9, 0, 0, 1.0, 0, 0)),
         ('вихід на 7-й день, якщо нижче входу', (0.30, 1.0, 0, 0, 0, 0, 168))]


def main():
    H = load(); names = S.all_names(); m = mask(H)
    print('годинних рядків-кандидатів (OI/кап >= 0.1):', len(H), '| монет', H.ci.nunique())
    EB = ev_bot(H, m); ER = ev_res(H, mask(H, use=('lo', 'mp', 'lr')))
    print('\n== Відтворення (останній рік, бачений; записано раніше: 249 угод +10.12% / 14 діб і +13.97% / 30 діб, стопи без комісії) ==')
    e = ER[(ER.t >= D(2026, 1, 5)) & (ER.caph > 0)]
    print(line('як у дослідженні, 30/100/14 діб', e, 'o0')); print(line('як у дослідженні, 30/100/30 діб', e, 'o1'))
    e = EB[(EB.t >= D(2026, 1, 5)) & (EB.caph > 0)]
    print(line('як у боті (усі умови щогодини), 14 діб', e, 'o0')); print(line('як у боті (усі умови щогодини), 30 діб', e, 'o1'))

    print('\n== LA1. Нові вікна, яких L1 ще не бачив (визначення як у боті) ==')
    for col, nm in (('o0', '14 діб'), ('o1', '30 діб')):
        for k in NEWP:
            print(line(PER[k][0] + ', ' + nm, EB[EB.per == k], col, top=2))
        print(line('УСІ НОВІ ВІКНА разом, ' + nm, EB[EB.per.isin(NEWP)], col, top=2))
        print(line('нові вікна, визначення як у дослідженні, ' + nm, ER[ER.per.isin(NEWP)], col, top=2))
    print('\n== Усі періоди (як у боті, 30/100/30 діб) ==')
    for k in range(len(PER)):
        print(line(PER[k][0], EB[EB.per == k], 'o1'))
    print(line('РАЗОМ усі періоди', EB, 'o1')); print(line('РАЗОМ, 14 діб', EB, 'o0')); print(line('РАЗОМ, тейк 200% / 30 діб', EB, 'o3'))
    print(line('разом, як у дослідженні, 30 діб', ER, 'o1'))

    print('\n== LA3. Сусідні пороги (як у боті, 30/100/30 діб; усі періоди | лише нові вікна) ==')
    for key, vals, nm in (('om', (0.10, 0.15, 0.20, 0.25, 0.30, 0.40), 'OI/кап >='), ('lo', (0.50, 0.65, 0.865, 1.00, 1.25, 1.50), 'від мінімуму 90 днів >='),
                          ('mp', (0.50, 0.70, 0.895, 1.20, 1.50, 9e9), 'найбільший ріст <='), ('lr', (-9, 0.20, 0.39, 0.60, 1.00), 'карта >')):
        for v in vals:
            E = ev_bot(H, mask(H, **{key: v})); a = E.o1.dropna(); n = E[E.per.isin(NEWP)].o1.dropna(); s = E[~E.per.isin(NEWP)].o1.dropna()
            print('  %-26s %-6s %4d угод %+6.2f%% | без 5 найкращих %+6.2f%% | бачені %4d: %+6.2f%% | нові %3d: %+6.2f%%'
                  % (nm, ('—' if abs(v) > 100 or v == -9 else '%.3g' % v), len(a), a.mean() * 100, a.sort_values().iloc[:-5].mean() * 100, len(s), s.mean() * 100, len(n), n.mean() * 100 if len(n) else np.nan))
    print('\n== LA4. Без однієї з умов ==')
    for drop, nm in (('om', 'без умови OI/кап (лишається >= 0.10)'), ('lo', 'без «від мінімуму 90 днів»'), ('mp', 'без «найбільший ріст»'), ('lr', 'без карти ліквідацій')):
        use = tuple(k for k in ('om', 'lo', 'mp', 'lr') if k != drop); E = ev_bot(H, mask(H, use=use)); print(line(nm, E, 'o1'))
        only = E[~mask(E, use=(drop,))]; print(line('   — з них ті, що умову «%s» НЕ проходять' % drop, only, 'o1'))

    print('\n== LA5. Концентрація (як у боті, 30/100/30 діб, усі періоди) ==')
    E = EB.dropna(subset=['o1']).copy(); E['s'] = [names[i] for i in E.ci]; g = E.groupby('s').o1.agg(['sum', 'count']).sort_values('sum', ascending=False)
    tot = E.o1.sum(); print('  монет %d; сума результатів %.1f «угодо-відсотків»; 5 найкращих монет дають %.0f%% суми: %s' % (len(g), tot * 100, g['sum'].head(5).sum() / tot * 100, ', '.join('%s %+.0f%% (%d)' % (s[:-4], r['sum'] * 100, r['count']) for s, r in g.head(5).iterrows())))
    rest = E[~E.s.isin(g.head(5).index)]; print('  без 5 найкращих монет: %d угод %+.2f%% на угоду; без 10: %+.2f%%' % (len(rest), rest.o1.mean() * 100, E[~E.s.isin(g.head(10).index)].o1.mean() * 100))
    E['mon'] = pd.to_datetime(E.t * 3600, unit='s').dt.strftime('%Y-%m'); mm = E.groupby('mon').o1.agg(['sum', 'count', 'mean'])
    print('  місяців %d, у плюсі %d; найкращий %s %+.0f%% (%d угод), найгірший %s %+.0f%% (%d)' % (len(mm), (mm['sum'] > 0).sum(), mm['sum'].idxmax(), mm['sum'].max() * 100, mm['count'][mm['sum'].idxmax()], mm['sum'].idxmin(), mm['sum'].min() * 100, mm['count'][mm['sum'].idxmin()]))
    print('  по місяцях (сума %, угод): ' + ' '.join('%s:%+.0f(%d)' % (k[2:], r['sum'] * 100, r['count']) for k, r in mm.iterrows()))
    EB.assign(s=[names[i] for i in EB.ci]).to_pickle('/tmp/ws2/l1_events_bot.pkl'); ER.assign(s=[names[i] for i in ER.ci]).to_pickle('/tmp/ws2/l1_events_res.pkl')

    dl = EB[(EB['tail'] > 0) & (EB.left < 722)]
    print('\n== LA6. Входи L1 в останні 30 діб перед зняттям монети з торгів (раніше такі угоди випадали з розрахунку) ==')
    print(line('перед делістингом (вихід за останньою ціною)', dl, 'o1', top=1) if len(dl) else '  таких входів немає')
    print('\n== Бот послідовно: без повторного входу, поки позиція відкрита; і LA7 інструменти виходу (30 діб) ==')
    seq = []; TR = {nm: [] for nm, _ in TOOLS}
    for ci, g in H[m].groupby('ci'):
        df = S.load_st(names[ci]); df = df.loc[:df.c.last_valid_index()]; t0 = int(df.index[0]); tail = bool(g['tail'].iloc[0] > 0)
        h, l, c = (df[k].values.astype(np.float64) for k in ('h', 'l', 'c')); P = np.cumsum(df.fr.values.astype(np.float64))
        free = -1; last = -10 ** 9
        for t, per in zip(g.t.values, g.per.values):
            i = int(t) - t0
            if i < free or t < last + 168:
                continue
            r, jx = tool(h, l, c, P, i, 0.30, 1.0, 0, 0, 0, 0, 0, 720, S.COST, S.SLIP, tail)
            if jx < 0:
                continue
            seq.append((ci, t, per, r, jx - i)); free = jx + 1; last = t
        for t, per in zip(EB[EB.ci == ci].t.values, EB[EB.ci == ci].per.values):
            i = int(t) - t0
            for nm, p in TOOLS:
                r, jx = tool(h, l, c, P, i, p[0], p[1], p[2], p[3], p[4], p[5], p[6], 720, S.COST, S.SLIP, tail)
                TR[nm].append((ci, t, per, r, jx - i))
    Q = pd.DataFrame(seq, columns=['ci', 't', 'per', 'r', 'dur'])
    print('  бот послідовно: %d угод %+.2f%% на угоду, без 5 найкращих %+.2f%%, плюсових %.0f%%, тримає в середньому %.1f доби | нові вікна %d угод %+.2f%% | бачені %d угод %+.2f%%'
          % (len(Q), Q.r.mean() * 100, Q.r.sort_values().iloc[:-5].mean() * 100, (Q.r > 0).mean() * 100, Q.dur.mean() / 24, Q.per.isin(NEWP).sum(), Q.r[Q.per.isin(NEWP)].mean() * 100, (~Q.per.isin(NEWP)).sum(), Q.r[~Q.per.isin(NEWP)].mean() * 100))
    Q.to_pickle('/tmp/ws2/l1_seq.pkl')
    base = pd.DataFrame(TR[TOOLS[0][0]], columns=['ci', 't', 'per', 'r', 'dur'])
    print('  %-44s %5s %8s %8s | %7s %7s %7s | %7s | %6s | %s' % ('інструмент', 'угод', 'на угоду', 'без 5', 'П1', 'П2', 'П3', 'нові U', 'діб', 'зараховано?'))
    for nm, _ in TOOLS:
        A = pd.DataFrame(TR[nm], columns=['ci', 't', 'per', 'r', 'dur']).dropna(subset=['r']); f = lambda k: A.r[A.per == k].mean() * 100; fb = lambda k: base.r[base.per == k].mean() * 100
        nw, nwb = A.r[A.per.isin(NEWP)].mean() * 100, base.r[base.per.isin(NEWP)].mean() * 100; w5, w5b = A.r.sort_values().iloc[:-5].mean() * 100, base.r.sort_values().iloc[:-5].mean() * 100
        ok = all(f(k) > fb(k) for k in (2, 4, 5)) and nw > nwb and w5 >= w5b
        print('  %-44s %5d %+7.2f%% %+7.2f%% | %+6.1f%% %+6.1f%% %+6.1f%% | %+6.1f%% | %5.1f | %s' % (nm, len(A), A.r.mean() * 100, w5, f(2), f(4), f(5), nw, A.dur.mean() / 24, 'база' if nm == TOOLS[0][0] else ('ТАК' if ok else 'ні')))
    pd.to_pickle(TR, '/tmp/ws2/l1_tools.pkl')


if __name__ == '__main__':
    main()
