"""PUB-4/5 (HYPOTHESES.md 11.12.2026): ознаки «режим плеча всього ринку» і ще чотири ознаки монети для рядків панелі WS2. Спершу nf_build.py.
ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/nf2_build.py → /tmp/ws3/nf2.npz"""
import os, sys, json, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, ws2_search as W

NFN = dict(mkt_oi24='ринок: медіана зміни OI за 24 год', mkt_oi168='ринок: медіана зміни OI за 7 діб', mkt_f='ринок: медіана фандингу за добу', mkt_fneg='ринок: частка монет із відʼємним фандингом', mkt_crowd='ринок: медіана натовпу',
           btc_oi24='BTC: зміна OI за 24 год', btc_f='BTC: фандинг за добу, %', stab7='стейблкоїни: зміна пропозиції за 7 діб', stab30='стейблкоїни: зміна пропозиції за 30 діб',
           sp_div24='потік тейкерів: спот мінус фʼючерс за 24 год', sp_div168='потік тейкерів: спот мінус фʼючерс за 7 діб', dbasis24='зміна базису за 24 год', dbasis168='зміна базису за 7 діб')

if __name__ == '__main__':
    assert S.CG3
    X, OL, OS, ci, t = W.load(); del OL, OS; NF = np.load('/tmp/ws3/nf.npz'); n = len(t); g = t; O = {}
    med = lambda x: pd.Series(x).groupby(g).transform('median').values.astype(np.float32)
    O['mkt_oi24'] = med(X['oi24']); O['mkt_oi168'] = med(X['oi168']); O['mkt_f'] = med(NF['fsum24']); O['mkt_crowd'] = med(X['crowd'])
    O['mkt_fneg'] = pd.Series(np.where(np.isfinite(X['f']), (X['f'] < 0).astype(float), np.nan)).groupby(g).transform('mean').values.astype(np.float32)
    B = S.load_st('BTCUSDT'); boi = (B.oi / B.oi.shift(24) - 1); bf = B.fr.fillna(0).rolling(24).sum() * 100
    O['btc_oi24'] = boi.reindex(t).values.astype(np.float32); O['btc_f'] = bf.reindex(t).values.astype(np.float32)
    st = json.load(open('/tmp/tvl/stables.json')); sv = pd.Series(st['v'], index=st['d'], dtype=float); sv = sv[sv > 0]; d = t // 24 - 1
    O['stab7'] = (sv.reindex(d).values / sv.reindex(d - 7).values - 1).astype(np.float32); O['stab30'] = (sv.reindex(d).values / sv.reindex(d - 30).values - 1).astype(np.float32)
    O['sp_div24'] = (X['snet24'] - X['fnet24']).astype(np.float32); O['sp_div168'] = (NF['snet168'] - NF['fnet168']).astype(np.float32)
    key = ci.astype(np.int64) * 10 ** 7 + t; bs = X['basis']
    for lag, nm in ((24, 'dbasis24'), (168, 'dbasis168')):
        j = np.searchsorted(key, key - lag); j = np.minimum(j, n - 1); ok = key[j] == key - lag; O[nm] = np.where(ok, bs - bs[j], np.nan).astype(np.float32)
    np.savez('/tmp/ws3/nf2.npz', **O); print('ознак %d; пропуски, %%:' % len(O), {k: round(float(np.isnan(v).mean() * 100), 1) for k, v in O.items()}); print('медіани:', {k: round(float(np.nanmedian(v)), 4) for k, v in O.items()})
