"""SL (HYPOTHESES.md 11.12.2026): старт спот-торгів на Binance для монети з ф'ючерсом → шорт. ST_SUP=cg3 python3 research/sl_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, dx_run as DX

VAR = (('стоп 50%, 7 діб', .5, 9., 168), ('стоп 50%, 14 діб', .5, 9., 336), ('стоп 50%, тейк 50%, 30 діб', .5, .5, 720))
DEL = (0, 1, 4, 24)


def main():
    names = S.all_names(); ev = []; acc = []
    try:
        G = pd.read_pickle('/tmp/ws3/ann_ev.pkl'); G = set(G[G.k == 'г Earn/Margin'].s)
    except Exception:
        G = set()
    for s in names:
        df = S.load_st(s); df = df.loc[:df.c.last_valid_index()]; h, l, c = (df[x].values.astype(float) for x in ('h', 'l', 'c')); sc = df.sc.values; n = len(c); g = df.index.values
        f = np.full(n, np.nan); f[:n - 168] = c[168:] / c[:n - 168] - 1; ok = np.isfinite(f); acc.append(pd.Series(f[ok].astype(np.float32), index=g[ok]))
        okc = np.isfinite(c) & (c > 0); oks = np.isfinite(sc) & (sc > 0)
        if not oks.any():
            continue
        i0 = int(np.argmax(okc)); j = int(np.argmax(oks))
        if j - i0 < 24:
            continue
        P = np.cumsum(np.nan_to_num(df.fr.values)); rec = {'s': s, 't': int(g[j]), 'age': j - i0, 'in_g': s in G, 'pre24': c[j] / c[max(j - 24, i0)] - 1, 'f168': f[j]}
        for d in DEL:
            for nm, st, tp, hd in VAR:
                rec['%s|+%d' % (nm, d)] = DX.dyn(h, l, c, P, j + d, -1, st, tp, hd, 0, 0, 0, S.COST, S.SLIP, True)[0] if j + d < n - 2 else np.nan
        ev.append(rec)
    E = pd.DataFrame(ev).sort_values('t').reset_index(drop=True); M = pd.concat(acc).groupby(level=0).mean(); E['x168'] = E.f168 - M.reindex(E.t.values).values; half = len(E) // 2
    print('подій %d (%s … %s); у (г) %d, поза (г) %d; рух фʼючерсу за 24 год ДО старту споту: середній %+.1f%%, медіана %+.1f%%' % (
        len(E), pd.Timestamp(E.t.min() * 3600, unit='s').date(), pd.Timestamp(E.t.max() * 3600, unit='s').date(), E.in_g.sum(), (~E.in_g).sum(), E.pre24.mean() * 100, E.pre24.median() * 100))
    print('надлишок за 7 діб проти ринку: усі %+.2f%% | у (г) %+.2f%% | поза (г) %+.2f%% (n %d, у мінусі %.0f%%)' % (E.x168.mean() * 100, E[E.in_g].x168.mean() * 100, E[~E.in_g].x168.mean() * 100, E[~E.in_g].x168.notna().sum(), (E[~E.in_g].x168 < 0).mean() * 100))
    base = None
    for nm, st, tp, hd in VAR:
        print('\n' + nm)
        for d in DEL:
            v = E['%s|+%d' % (nm, d)]; a = v.dropna(); h1 = v[:half].mean(); h2 = v[half:].mean(); o = v[~E.in_g].dropna()
            print('   вхід +%2d год: на угоду %+6.2f%% (половини %+6.2f%% / %+6.2f%%) | плюсових %2.0f%% | медіана %+5.1f%% | без 3 найкращих %+6.2f%% | втрата гірше −40%%: %2.0f%% | поза (г): %+6.2f%% (n %d) | n %d' % (
                d, a.mean() * 100, h1 * 100, h2 * 100, (a > 0).mean() * 100, a.median() * 100, a.sort_values()[:-3].mean() * 100, (a <= -.4).mean() * 100, o.mean() * 100 if len(o) else np.nan, len(o), len(a)))
            if nm == VAR[0][0] and d == 0:
                base = (a.mean(), h1, h2, a.sort_values()[:-3].mean())
            if nm == VAR[0][0] and d == 1:
                ok = base[0] >= .04 and base[1] > 0 and base[2] > 0 and base[3] > 0 and a.mean() >= .6 * base[0]; print('   Критерій SL:', 'ЗАРАХОВАНО' if ok else 'не пройдено')
    k = VAR[0][0] + '|+1'; E['y'] = pd.to_datetime(E.t * 3600, unit='s').dt.year
    print('\nпо роках (стоп 50%, 7 діб, вхід +1 год):', {int(y): (len(q), round(q[k].mean() * 100, 1)) for y, q in E.groupby('y')})
    for lab, m in (('фʼючерс 1–7 діб', E.age < 168), ('7–60 діб', (E.age >= 168) & (E.age < 1440)), ('старший за 60 діб', E.age >= 1440)):
        q = E[m][k].dropna(); print('   %-20s n %2d: %+6.2f%%, плюсових %.0f%%' % (lab, len(q), q.mean() * 100, (q > 0).mean() * 100))
    for lab, m in (('перед стартом росла > +20% за 24 год', E.pre24 > .2), ('0…+20%', (E.pre24 > 0) & (E.pre24 <= .2)), ('падала', E.pre24 <= 0)):
        q = E[m][k].dropna(); print('   %-38s n %2d: %+6.2f%%, плюсових %.0f%%' % (lab, len(q), q.mean() * 100, (q > 0).mean() * 100))
    E.to_pickle('/tmp/ws3/sl_ev.pkl')


if __name__ == '__main__':
    assert S.CG3; main()
