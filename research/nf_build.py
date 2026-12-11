"""NF (HYPOTHESES.md 11.12.2026): нова партія похідних ознак для рядків панелі WS2. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/nf_build.py → /tmp/ws3/nf.npz"""
import os, sys, time, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
from numba import njit
import st_lib as S, ws2_search as W

NFN = dict(topacc='топи: лонг/шорт рахунків', dtopacc24='топи (рахунки): зміна за 24 год', top_div='топи: позиції мінус рахунки', crowd_top='натовп мінус топи', crowd_z='натовп проти своїх 30 діб (z)', toppos_z='топи проти своїх 30 діб (z)',
           dcrowd168='натовп: зміна за 7 діб', dtop168='топи: зміна за 7 діб', fsum24='фандинг за добу, %', f_z='фандинг проти своїх 30 діб (z)', fneg7='виплат <= −0.05% за 7 діб', fnet168='потік тейкерів фʼючерс за 7 діб',
           snet168='потік тейкерів спот за 7 діб', spot_share='спот-обсяг / обсяг фʼючерсу', spot_rel='спот-обсяг доби / тижневий', nospot='спота на Binance немає', oi_px24='OI мінус ціна за 24 год', oi_hi90='OI від свого максимуму 90 діб',
           oi_lo90='OI від свого мінімуму 90 діб', vol_ratio='волатильність доби / тижня', upwick24='верхні тіні за добу', dnwick24='нижні тіні за добу', green72='частка зелених годин за 72 год', vwap168='ціна до середньозваженої за 7 діб',
           rpos168='місце в діапазоні 7 діб', d_hi24='від максимуму доби', spike24='частка найбільшої години в обсязі доби', t_hi90='діб від максимуму 90 діб', t_lo90='діб від мінімуму 90 діб', t_pump='діб від останнього пампу +50%',
           rs24='місце серед монет за 24 год', rs168='місце серед монет за 7 діб', breadth24='частка монет із ростом >= 10% за добу', rel24='рух проти ринку за 24 год', rel168='рух проти ринку за 7 діб', lprice='log10 ціни')


@njit(cache=True)
def since_ext(x, win, mx):
    n = len(x); out = np.full(n, np.nan); dq = np.empty(n, np.int64); a = 0; b = 0
    for i in range(n):
        v = x[i]
        if not np.isfinite(v):
            continue
        while b > a and ((x[dq[b - 1]] <= v) if mx else (x[dq[b - 1]] >= v)):
            b -= 1
        dq[b] = i; b += 1
        while dq[a] <= i - win:
            a += 1
        out[i] = i - dq[a]
    return out


@njit(cache=True)
def since_pump(c, cap):
    n = len(c); out = np.full(n, float(cap)); last = -10 ** 9
    for i in range(72, n):
        if c[i - 72] > 0 and c[i] / c[i - 72] - 1 >= 0.5:
            last = i
        if i - last < cap:
            out[i] = i - last
    return out


def feats(df):
    o, h, l, c, qv, fnet, oi, ta, tp, cr, sc, sqv, snet = (df[x].values.astype(np.float64) for x in ('o', 'h', 'l', 'c', 'qv', 'fnet', 'oi', 'topacc', 'toppos', 'crowd', 'sc', 'sqv', 'snet'))
    fr = np.nan_to_num(df.fr.values.astype(np.float64)); s = pd.Series; sh = lambda x, k: np.r_[np.full(k, np.nan), x[:-k]]; z0 = np.nan_to_num; R = {}
    R['topacc'] = ta; R['dtopacc24'] = ta - sh(ta, 24); R['top_div'] = tp - ta; R['crowd_top'] = cr - tp
    for nm, x in (('crowd_z', cr), ('toppos_z', tp)):
        m = s(x).rolling(720, min_periods=360).mean(); sd = s(x).rolling(720, min_periods=360).std(); R[nm] = ((x - m) / sd.where(sd > 0)).values
    R['dcrowd168'] = cr - sh(cr, 168); R['dtop168'] = tp - sh(tp, 168)
    f24 = s(fr).rolling(24).sum() * 100; R['fsum24'] = f24.values; sd = f24.rolling(720, min_periods=360).std(); R['f_z'] = ((f24 - f24.rolling(720, min_periods=360).mean()) / sd.where(sd > 0)).values
    R['fneg7'] = s((fr <= -0.0005).astype(float)).rolling(168).sum().values
    q = s(z0(qv)); q168 = q.rolling(168).sum(); R['fnet168'] = (s(z0(fnet)).rolling(168).sum() / q168.where(q168 > 0)).values
    sq = s(z0(sqv)); sq168 = sq.rolling(168).sum(); R['snet168'] = (s(z0(snet)).rolling(168).sum() / sq168.where(sq168 > 0)).values
    s24 = sq.rolling(24).sum(); q24 = q.rolling(24).sum(); R['spot_share'] = (s24.where(s24 > 0) / q24.where(q24 > 0)).values; prev = (sq.rolling(192).sum() - s24) / 7; R['spot_rel'] = (s24.where(s24 > 0) / prev.where(prev > 0)).values
    R['nospot'] = (~(np.isfinite(sc) & (sc > 0))).astype(np.float64)
    R['oi_px24'] = oi / sh(oi, 24) - c / sh(c, 24); so = s(np.where(oi > 0, oi, np.nan)); R['oi_hi90'] = (so / so.rolling(2160, min_periods=720).max() - 1).values; R['oi_lo90'] = (so / so.rolling(2160, min_periods=720).min() - 1).values
    ret = s(c / sh(c, 1) - 1); v7 = ret.rolling(168).std(); R['vol_ratio'] = (ret.rolling(24).std() / v7.where(v7 > 0)).values
    rng = h - l; ok = rng > 0; up = np.where(ok, (h - np.maximum(o, c)) / np.where(ok, rng, 1), 0.0); dn = np.where(ok, (np.minimum(o, c) - l) / np.where(ok, rng, 1), 0.0)
    R['upwick24'] = s(up).rolling(24).mean().values; R['dnwick24'] = s(dn).rolling(24).mean().values; R['green72'] = s((c > o).astype(float)).rolling(72).mean().values
    den = s(np.where(c > 0, z0(qv) / np.where(c > 0, c, 1), 0.0)).rolling(168).sum(); R['vwap168'] = (c / (q168 / den.where(den > 0)) - 1).values
    lo7 = s(l).rolling(168).min(); hi7 = s(h).rolling(168).max(); d7 = (hi7 - lo7); R['rpos168'] = ((c - lo7) / d7.where(d7 > 0)).values; R['d_hi24'] = (c / s(h).rolling(24).max() - 1).values
    R['spike24'] = (q.rolling(24).max() / q24.where(q24 > 0)).values
    R['t_hi90'] = since_ext(h, 2160, True) / 24; R['t_lo90'] = since_ext(l, 2160, False) / 24; R['t_pump'] = since_pump(np.nan_to_num(c), 2160) / 24; R['lprice'] = np.log10(np.where(c > 0, c, np.nan))
    return R


if __name__ == '__main__':
    assert S.CG3
    t0 = time.time(); X, OL, OS, ci, t = W.load(); del OL, OS; names = S.all_names(); n = len(t); OUT = {k: np.full(n, np.nan, np.float32) for k in NFN}
    st = np.flatnonzero(np.r_[True, ci[1:] != ci[:-1]]); en = np.r_[st[1:], n]
    for a, b in zip(st, en):
        df = S.load_st(names[int(ci[a])]); i = (t[a:b] - int(df.index[0])).astype(np.int64); ok = (i >= 0) & (i < len(df)); R = feats(df)
        for k, v in R.items():
            OUT[k][a:b][ok] = v[i[ok]]
    r24 = pd.Series(X['r24']); r168 = pd.Series(X['r168']); g = pd.Series(t)
    OUT['rs24'] = r24.groupby(g.values).rank(pct=True).values.astype(np.float32); OUT['rs168'] = r168.groupby(g.values).rank(pct=True).values.astype(np.float32)
    OUT['breadth24'] = (r24 >= .10).astype(float).where(r24.notna()).groupby(g.values).transform('mean').values.astype(np.float32)
    OUT['rel24'] = (X['r24'] - X['mkt24']).astype(np.float32); OUT['rel168'] = (X['r168'] - X['mkt168']).astype(np.float32)
    np.savez(os.environ.get('WS2_OUT', '/tmp/ws3') + '/nf.npz', **OUT); print('рядків %d, ознак %d, %d с' % (n, len(OUT), time.time() - t0))
    print('пропуски, %:', {k: round(float(np.isnan(v).mean() * 100), 1) for k, v in OUT.items() if np.isnan(v).mean() > .03}); print('медіани:', {k: round(float(np.nanmedian(v)), 3) for k, v in OUT.items()})
