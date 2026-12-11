"""BYO (HYPOTHESES.md 11.12.2026): монети, які є лише на Bybit (botlog/bybit_only → /tmp/byo) — v2/S1b і CR тими самими порогами. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/byo_run.py"""
import os, sys, glob, gzip, json, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, bth_lib as L, dx_run as DX

ALIAS = {'1000000BABYDOGE', '1000NEIROCTO', 'BEAM', 'RAYDIUM', 'SHIB1000', 'SOLAYER', 'BROCCOLI', 'PUMPFUN', 'SKYAI1', 'ETHBTC'}      # та сама монета є на Binance під іншою назвою (або це пара, а не монета)
CRYPTO = {'1000BTT', 'AIOZ', 'BOBA', 'CORE', 'CRO', 'DBR', 'FLR', 'HNT', 'MNT', 'VELO', 'ZBCN', 'PEAQ', 'XDC', 'SOSO', 'OKB', 'APEX', 'PLAYSOUT', 'BLEND', '10000NEX', 'DATA', 'PURR', 'CASHCAT', 'AEON', 'NESA', 'NIULAI', 'DGAI', 'STONK',
          'DRV', 'DNA', 'AXIS', 'OROCHI', 'STRN', 'HORIZON', 'XDP', 'KII', 'FLY', 'POET', 'GLXY'}


def frame(d):
    t = np.array(d['t']); df = pd.DataFrame({'o': d['o'], 'h': d['h'], 'l': d['l'], 'c': d['c'], 'qv': d['q']}, index=t).astype(float); df = df[~df.index.duplicated()].sort_index(); df = df.reindex(range(int(df.index[0]), int(df.index[-1]) + 1))
    oi = pd.Series({int(a): float(b) for a, b in d['oi']}); ls = pd.Series({int(a): float(b) for a, b in d['ls']}); fr = pd.Series({int(a) // 60: float(b) for a, b in d['fr']})
    df['oi'] = oi.reindex(df.index).ffill(limit=3); b = ls.reindex(df.index).ffill(limit=3); df['crowd'] = b / (1 - b).where(b < 1); df['fr'] = fr.reindex(df.index).fillna(0.0); df['flast'] = fr.reindex(df.index).ffill()
    for q in ('fnet', 'topacc', 'toppos', 'sc', 'sqv', 'snet'):
        df[q] = np.nan
    return df


if __name__ == '__main__':
    src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'faith_run.py')).read(); g = {'L': L, 'np': np, 'pd': pd}; exec(src[src.index('STOP,TP'):src.index("SKIP=(")], g); sim = g['sim']
    kinds = {'акції, фонди, валюти': 0, 'та сама монета є на Binance': 0, 'криптомонети лише на Bybit': 0}; rows = []; info = []
    for f in sorted(glob.glob('/tmp/byo/*.json.gz')):
        d = json.load(gzip.open(f, 'rt')); b = d.get('base') or ''
        k = 'та сама монета є на Binance' if b in ALIAS else 'криптомонети лише на Bybit' if b in CRYPTO else 'акції, фонди, валюти'; kinds[k] += 1
        if k != 'криптомонети лише на Bybit' or len(d['t']) < 400:
            continue
        df = frame(d); F = L.feats(df); oiusd = df.oi * df.c; info.append((b, len(df), d.get('turn24', 0), float(F.qv24.median()), float(oiusd.median())))
        for lab, qmin in (('v2 як є (обіг > $3 млн)', 3e6), ('v2, обіг > $0.5 млн', 5e5)):
            m = pd.Series((F.f <= -0.05) & (F.oi24 >= 0.15) & (F.r24 >= 0) & (F.f >= -0.15) & (F.qv24 > qmin) & (oiusd < 1.1e7), index=F.index).fillna(False).values
            if m.any() and len(df) > 24 * 10:
                rows += [(lab, b, x[0], x[1]) for x in sim(df, m, 'single')]
        h, l, c = (df[q].values.astype(float) for q in ('h', 'l', 'c')); P = np.cumsum(np.nan_to_num(df.fr.values)); t0 = int(df.index[0]); last = -10 ** 9
        for i in np.flatnonzero(((df.crowd >= 2.873) & (oiusd >= 12.6e6)).values):
            if i - last < 168:
                continue
            last = i; r, jx = DX.dyn(h, l, c, P, int(i), -1, 0.5, 0.5, 720, 0, 0, 0, S.COST, S.SLIP, True)
            if np.isfinite(r):
                rows.append(('CR як є', b, t0 + i, r))
    print("завантажено 153 контракти Bybit, яких немає на ф'ючерсах Binance за назвою:", kinds)
    I = pd.DataFrame(info, columns=['монета', 'годин', 'обіг24', 'медіана обігу за добу', 'медіана OI $']).sort_values('медіана обігу за добу', ascending=False)
    print('криптомонети лише на Bybit з історією: %d; медіана добового обігу по них $%.2f млн; з обігом > $3 млн: %d; > $0.5 млн: %d; медіана OI $%.2f млн' % (len(I), I['медіана обігу за добу'].median() / 1e6, (I['медіана обігу за добу'] > 3e6).sum(), (I['медіана обігу за добу'] > 5e5).sum(), I['медіана OI $'].median() / 1e6))
    print(I.head(10).assign(**{'медіана обігу за добу': lambda z: (z['медіана обігу за добу'] / 1e6).round(2), 'медіана OI $': lambda z: (z['медіана OI $'] / 1e6).round(2), 'обіг24': lambda z: (z['обіг24'] / 1e6).round(2)}).to_string(index=False))
    E = pd.DataFrame(rows, columns=['k', 's', 't', 'r'])
    for k, gq in E.groupby('k'):
        print('%-26s угод %3d на %2d монетах | на угоду %+.2f%% | плюсових %.0f%% | найбільше угод: %s' % (k, len(gq), gq.s.nunique(), gq.r.mean() * 100, (gq.r > 0).mean() * 100, gq.s.value_counts().head(4).to_dict()))
    if not len(E):
        print('сигналів немає')
    T0 = int(pd.Timestamp('2024-11-01').timestamp() // 3600); B = pd.read_pickle('/tmp/cgx/s1b.pkl'); B = B[B.t >= T0]; print('для порівняння, Binance v2/S1b за той самий період: %d угод, на угоду %+.2f%%' % (len(B), B.r.mean() * 100))
