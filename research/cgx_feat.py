"""CGX (HYPOTHESES.md 11.12.2026): денні ознаки з додаткових даних CoinGecko (гілки bt-cg3, bt-cg3x → /tmp/cgx). Значення з індексом d відоме на початок доби d (UTC).
ST_SUP=cg3 python3 research/cgx_feat.py → /tmp/cgx/feat.pkl"""
import os, sys, json, gzip; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
import st_lib as S

D0, D1 = 19631, 20800                       # 01.10.2023 … із запасом
CATS = {'meme': ('meme',), 'ai': ('artificial intelligence', 'ai agents', 'ai framework', 'ai applications'), 'depin': ('depin',), 'l1l2': ('layer 1 (l1)', 'layer 2 (l2)'), 'defi': ('decentralized finance (defi)',), 'game': ('gaming (gamefi)', 'play to earn')}


def ser(pairs, ms=True):
    d = {}
    for p in pairs or []:
        try:
            v = float(p[1])
        except (TypeError, ValueError):
            continue
        d[int(p[0] // (86400000 if ms else 86400))] = v
    return pd.Series(d, dtype=float).sort_index().reindex(range(D0, D1))


def main():
    J = json.load(gzip.open('/tmp/cgx/cg3_hist.json.gz', 'rt')); X = json.load(gzip.open('/tmp/cgx/x_dex.json.gz', 'rt')); C = json.load(gzip.open('/tmp/cgx/x_coins.json.gz', 'rt'))
    E = json.load(gzip.open('/tmp/cgx/x_exvol.json.gz', 'rt')); G = json.load(gzip.open('/tmp/cgx/x_global.json.gz', 'rt'))
    names = S.all_names(); out = {}; cov = dict(vol=0, dex=0, hold=0, cat=0)
    kr = (ser(E['upbit']) + ser(E['bithumb'])) / ser(E['binance']); krsh = kr.rolling(7, min_periods=5).mean() / kr.shift(7).rolling(30, min_periods=20).mean()
    fg = pd.Series({int(p[0] // 86400000): float(p[1]) for p in G['fng']['fear_and_greed']}).sort_index().reindex(range(D0, D1)).shift(1)
    mkt = pd.DataFrame({'krsh': krsh, 'fng': fg, 'dfng': fg - fg.shift(7)})
    for s in names:
        v = J.get(s)
        if not v:
            continue
        df = S.load_st(s); qv = df.qv if 'qv' in df else df.v * df.c; fut = qv.groupby(df.index // 24).sum().reindex(range(D0, D1)).shift(1)        # обіг ф'ючерсу за попередню добу
        vol = ser(v['vol']); mc = ser(v['mc']); F = pd.DataFrame({'fdom': fut / vol.where(vol > 0), 'vol_mc': vol / mc.where(mc > 0)}); cov['vol'] += int(vol.notna().sum() > 30)
        x = X.get(s) or {}
        if x:
            dv = None; best = None
            for ch in x.values():
                o = ch.get('ohlcv') or []
                if o:
                    q = pd.Series({int(p[0] // 86400): float(p[2] or 0) for p in o}).sort_index(); q = q[~q.index.duplicated()]; q = q.reindex(range(int(q.index.min()), D1)).fillna(0.0)
                    dv = q if dv is None else dv.add(q, fill_value=0.0)
                hh = [(pd.Timestamp(p[0]).value // 86400000000000, float(p[1])) for p in ch.get('holders') or [] if p[1]]
                if hh and (best is None or hh[-1][1] > best[-1][1]):
                    best = hh
            if dv is not None:
                dv = dv.reindex(range(D0, D1)).shift(1); d7 = dv.rolling(7, min_periods=7).sum(); F['dexsh'] = d7 / vol.rolling(7, min_periods=5).sum().where(lambda z: z > 0)
                F['dexchg'] = (d7 / 7) / dv.shift(7).rolling(30, min_periods=30).mean().where(lambda z: z > 0); cov['dex'] += 1
            if best:
                h = pd.Series(dict(best)).sort_index(); h = h[~h.index.duplicated()].reindex(range(int(h.index.min()), D1)).ffill(limit=10).reindex(range(D0, D1)).shift(1); h = h.where(h > 100)
                F['hold30'] = h / h.shift(30) - 1; cov['hold'] += 1
        cs = [c.lower() for c in (C.get(s) or {}).get('categories') or []]
        for k, keys in CATS.items():
            F[k] = float(any(any(q in c for q in keys) for c in cs)) if cs else np.nan
        cov['cat'] += bool(cs); out[s] = F.astype(np.float32)
    pd.to_pickle({'coin': out, 'mkt': mkt}, '/tmp/cgx/feat.pkl'); print('монет', len(out), cov)
    A = pd.concat(out.values()); print('частка монето-днів із значенням:', {c: round(float(A[c].notna().mean()), 3) for c in A.columns})
    print(A.describe(percentiles=[.05, .33, .5, .67, .95]).T[['count', '5%', '33%', '50%', '67%', '95%']].round(4).to_string()); print(mkt.dropna(how='all').describe().T.round(3).to_string())


if __name__ == '__main__':
    assert S.CG3; main()
