"""DEXH (HYPOTHESES.md 11.12.2026): сплеск обсягу на DEX, поки на Binance тихо → рух ф'ючерсу далі. Дані: гілки bt-cgdh-0..7 → /tmp/cgdh/dexh_*.json.gz. ST_SUP=cg3 python3 research/dexh_run.py"""
import os, sys, glob, gzip, json, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S


def tweek(v, t):
    g = pd.DataFrame({'v': v - v.mean(), 'w': t // 168}).groupby('w').v.sum().values
    return v.mean() / max(np.sqrt((g ** 2).sum()) / len(v), 1e-12)


def main():
    DX = {}
    for f in sorted(glob.glob('/tmp/cgdh/dexh_*.json.gz')):
        DX.update(json.load(gzip.open(f, 'rt')))
    rows = []; acc = {k: [] for k in ('f24', 'f72', 'u20')}; ncoin = 0; hours = 0
    for s in S.all_names():
        df = S.load_st(s); df = df.loc[:df.c.last_valid_index()]
        if len(df) < 1500:
            continue
        c = df.c; g = df.index.values; n = len(c); cv = c.values
        F = {}
        for hz in (24, 72):
            f = np.full(n, np.nan); f[:n - hz] = cv[hz:] / cv[:n - hz] - 1; F[hz] = f
        mx = df.h[::-1].rolling(72, min_periods=48).max()[::-1].shift(-1).values / cv - 1
        for k, v in (('f24', F[24]), ('f72', F[72]), ('u20', (mx >= .2) + 0 * mx)):
            ok = np.isfinite(v); acc[k].append(pd.Series(v[ok].astype(np.float32), index=g[ok]))
        d = DX.get(s)
        if not d or len(d['t']) < 500:
            continue
        ncoin += 1; th = np.array(d['t']) // 3600; dv = pd.Series(d['v'], index=th); dc = pd.Series(d['c'], index=th).replace(0, np.nan)
        dv = dv[~dv.index.duplicated()].reindex(g).fillna(0.0); dc = dc[~dc.index.duplicated()].reindex(g).ffill(limit=48); live = (g >= th.min()) & (g <= th.max()); hours += int(live.sum())
        v6 = dv.rolling(6, min_periods=6).sum(); med = v6.shift(6).rolling(168, min_periods=120).median(); r6 = c / c.shift(6) - 1; d6 = dc / dc.shift(6) - 1
        sig = (live & (v6 >= 5 * med) & (v6 >= 2e4) & (med > 0) & (r6.abs() <= 0.03)).values; last = -10 ** 9
        for i in np.flatnonzero(sig):
            if i - last < 72:
                continue
            last = i; rows.append((s, g[i], F[24][i], F[72][i], mx[i], v6.values[i], v6.values[i] / med.values[i], r6.values[i], d6.values[i] - r6.values[i] if np.isfinite(d6.values[i]) else np.nan))
    E = pd.DataFrame(rows, columns=['s', 't', 'f24', 'f72', 'mx', 'v6', 'mult', 'r6', 'prem']); M = {k: pd.concat(v).groupby(level=0).mean() for k, v in acc.items()}
    for k in ('f24', 'f72'):
        E['x' + k[1:]] = E[k] - M[k].reindex(E.t.values).values
    E['cu'] = M['u20'].reindex(E.t.values).values; E['te'] = E.t >= S.T_L
    print('монет із погодинним DEX: %d (%.1f млн монето-годин); подій %d (навчання %d, останній рік %d); медіана: обсяг за 6 год $%.0f тис., у %.1f раза більше звичайного' % (
        ncoin, hours / 1e6, len(E), (~E.te).sum(), E.te.sum(), E.v6.median() / 1e3, E.mult.median()))

    def line(lab, g):
        if len(g) < 30:
            return '  %-52s n %4d — мало' % (lab, len(g))
        o = '  %-52s n %4d | ' % (lab, len(g))
        for k, nm in (('x24', '24 год'), ('x72', '72 год')):
            v = g[k].dropna(); o += '%s %+.2f%% (t %+.1f) | ' % (nm, v.mean() * 100, tweek(v.values, g.loc[v.index, 't'].values))
        return o + 'сплеск +20%% за 72 год: %.1f%% (звичайно %.1f%%, у %.1f раза)' % ((g.mx >= .2).mean() * 100, g.cu.mean() * 100, (g.mx >= .2).mean() / max(g.cu.mean(), 1e-9))

    def crit(g):
        a, b = g[~g.te], g[g.te]
        if len(g) < 300 or len(a) < 50 or len(b) < 50:
            return False
        va, vb = a.x72.dropna(), b.x72.dropna()
        return bool(va.mean() >= .015 and tweek(va.values, a.loc[va.index, 't'].values) >= 3 and vb.mean() > 0 and tweek(vb.values, b.loc[vb.index, 't'].values) >= 2 and (a.mx >= .2).mean() >= 1.5 * a.cu.mean() and (b.mx >= .2).mean() >= 1.5 * b.cu.mean())
    for lab, m in (('ГОЛОВНИЙ: сплеск обсягу DEX, на Binance тихо', E.t > 0), ('ВАРІАНТ: те саме + ціна на DEX на 2 в.п.+ вища', E.prem >= .02), ('дзеркально: ціна на DEX на 2 в.п.+ нижча', E.prem <= -.02)):
        g = E[m]; print(line(lab, g)); print(line('    навчання', g[~g.te])); print(line('    останній рік', g[g.te]))
        if 'дзеркально' not in lab:
            print('    Критерій:', 'ЗАРАХОВАНО' if crit(g) else 'не пройдено')
    print('Описово:'); print(line('обсяг у 10+ разів більший за звичайний', E[E.mult >= 10])); print(line('обсяг за 6 год >= $100 тис.', E[E.v6 >= 1e5])); print(line('Binance за ці 6 год у плюсі (0…+3%)', E[E.r6 > 0])); print(line('Binance у мінусі (−3…0%)', E[E.r6 <= 0]))
    E.to_pickle('/tmp/ws3/dexh_ev.pkl')


if __name__ == '__main__':
    assert S.CG3; main()
