"""Угоди v2 за хвилинною моделлю (B0: лімітка +2%, стоп 8, тейк 12, 72 год) у таблицю для порівняння бірж (VN, HYPOTHESES.md 10.12.2026).
Пише research/replay/v2_trades.csv: монета, година сигналу, ціна сигналу, хвилина входу/виходу від початку години t+1, вид виходу,
рух ціни (частка), фандинг Binance за ті самі години. Запуск: python3 research/venue_prep.py"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
import exits_run as E, tight_run as TR

data = E.load()
T = pd.read_pickle('/tmp/trades3y.pkl'); YI = {(r.sym, int(r.t)): int(r.yi) for r in T[(T.S1b == 1) & (T.oiusd < 11e6)].itertuples()}; cache = {}


def H(s, t):
    k = (s, YI.get((s, t), 2))
    if k not in cache:
        cache[k] = TR.hy(*k)
    return cache[k]


rows = []
for idx, sym, t, px, P in data:
    for n in range(len(idx)):
        s, tt = str(sym[n]), int(t[n]); r = E.leg(P[n], 1.02, E.H72)
        if r is None:
            rows.append((s, tt, float(px[n]), -1, -1, 'nofill', 0.0, 0.0)); continue
        pn, kf, ke, kind = r
        fr = H(s, tt).fr; h0, h1 = tt + 1 + kf // 60, tt + 1 + ke // 60
        f = float(fr[(fr.index > h0) & (fr.index <= h1)].sum())
        rows.append((s, tt, float(px[n]), int(kf), int(ke), kind, float(pn), f))
D = pd.DataFrame(rows, columns=['sym', 't', 'px', 'kf', 'ke', 'kind', 'pn', 'f_bn'])
D['res_bn'] = np.where(D.kind == 'nofill', 0.0, D.pn - E.COST - np.where(D.kind == 'stop', E.SLIP, 0) + D.f_bn)
D.to_csv('research/replay/v2_trades.csv', index=False, float_format='%.6g')
F = D[D.kind != 'nofill']
print('сигналів %d, налилось %d; на угоду %+.2f%%; рух ціни %+.2f%%; фандинг %+.2f%%' % (len(D), len(F), F.res_bn.mean() * 100, F.pn.mean() * 100, F.f_bn.mean() * 100))
