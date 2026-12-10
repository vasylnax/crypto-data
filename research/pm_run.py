"""PM/OM (HYPOTHESES.md 10.12.2026): шорт після величезного росту або при OI, великому відносно капіталізації, з великим стопом.
Потрібні /tmp/bth_* і (для OM) /tmp/cg.json (CoinGecko: id, symbol, ціна, монет в обігу, кап., обсяг).
Запуск: python3 research/pm_run.py"""
import glob, json, math, os, re, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
from numba import njit
import bth_lib as L
from search_run import DIRS, T_Y2, T_L, SKIP, COST, SLIP
from tt_run import TRADFI

EX = [(st, tp, hd) for st in (0.5, 1.0) for tp in (0.3, 0.5, 10.0) for hd in (168, 336, 720)]
EXN = ['стоп %d%% / %s / %d діб' % (st * 100, 'тейк %d%%' % (tp * 100) if tp < 5 else 'без тейка', hd // 24) for st, tp, hd in EX]


@njit(cache=True)
def short_out(h, l, c, fr, i, stop, tp, hold):
    e = c[i]; N = len(c)
    if not (e > 0) or i + hold + 1 >= N:
        return np.nan
    pn = np.nan; je = -1; tm = False
    for j in range(i + 1, i + hold + 1):
        if not (h[j] > 0) or not (l[j] > 0):
            continue
        if h[j] >= e * (1 + stop):
            pn = -stop - SLIP; je = j; break
        if l[j] <= e * (1 - tp):
            pn = tp; je = j; break
    if je < 0:
        je = i + hold; tm = True; q = je
        while q > i and not (c[q] > 0):
            q -= 1
        if q == i:
            return np.nan
        pn = 1 - c[q] / e
    fs = 0.0
    for q in range(i + 2, min(je + (2 if tm else 1), N)):
        fs += fr[q]
    return max(pn - COST + fs, -stop - SLIP)


def supply_map(names_last):
    """Binance-символ -> монет в обігу в одиницях контракту (за CoinGecko), з перевіркою ціною."""
    try:
        CG = json.load(open('/tmp/cg.json'))
    except Exception:  # noqa: BLE001
        return {}
    by = {}
    for cid, sym, px, sup, mc, vol in CG:
        if sym and px and sup:
            by.setdefault(sym.lower(), []).append((px, sup, mc or 0))
    out = {}
    for s, last in names_last.items():
        b = s[:-4]; m = 1.0
        mm = re.match(r'^(1000000|10000|1000|1M)(.+)$', b)
        if mm:
            m = {'1000000': 1e6, '10000': 1e4, '1000': 1e3, '1M': 1e6}[mm.group(1)]; b = mm.group(2)
        cs = by.get(b.lower(), [])
        best = None
        for px, sup, mc in cs:
            if last and last > 0:
                r = abs(math.log(px * m / last))
                if r < math.log(1.3) and (best is None or r < best[0]):
                    best = (r, sup / m)
        if best:
            out[s] = best[1]
    return out


def main():
    D = {}; last = {}
    for d, yi in DIRS:
        for fn in sorted(glob.glob(d + '/*.npz')):
            s = os.path.basename(fn)[:-4]
            if s in SKIP or s in TRADFI:
                continue
            try:
                df = L.load(fn)
            except Exception:  # noqa: BLE001
                continue
            ix = pd.RangeIndex(int(df.index.min()), int(df.index.max()) + 1); df = df.reindex(ix); df['fr'] = df.fr.fillna(0.0)
            if df.c.notna().sum() < 24 * 30:
                continue
            D[(s, yi)] = df
            if yi == 2:
                cc = df.c.dropna(); last[s] = float(cc.iloc[-1]) if len(cc) else None
    SUP = supply_map(last); print('монет з капіталізацією (CoinGecko, перевірено ціною):', len(SUP), 'із', len(last))
    ev = {k: [] for k in ('PM1 7д >= +100%', 'PM1 7д >= +200%', 'PM1 7д >= +300%', 'PM2 30д >= +100%', 'PM2 30д >= +200%', 'PM2 30д >= +300%',
                          'OM OI/кап >= 0.2', 'OM OI/кап >= 0.5', 'OM OI/кап >= 1.0', 'OMP OI/кап >= 0.2 і 7д >= +100%')}
    base_rows = {}
    for (s, yi), df in D.items():
        lo, hi = {0: (0, T_Y2), 1: (T_Y2, T_L), 2: (T_L, 10 ** 9)}[yi]
        t = df.index.values; c = df.c; qv24 = df.qv.rolling(24).sum().values
        r7 = (c / c.shift(168) - 1).values; r30 = (c / c.shift(720) - 1).values
        sup = SUP.get(s); om = (df.oi * c / (c * sup)).values if sup else np.full(len(df), np.nan)
        ok = (t >= lo) & (t < hi) & (qv24 >= 3e6) & np.isfinite(c.values) & (t <= t.max() - 722)
        conds = {'PM1 7д >= +100%': r7 >= 1, 'PM1 7д >= +200%': r7 >= 2, 'PM1 7д >= +300%': r7 >= 3, 'PM2 30д >= +100%': r30 >= 1, 'PM2 30д >= +200%': r30 >= 2,
                 'PM2 30д >= +300%': r30 >= 3, 'OM OI/кап >= 0.2': om >= 0.2, 'OM OI/кап >= 0.5': om >= 0.5, 'OM OI/кап >= 1.0': om >= 1.0,
                 'OMP OI/кап >= 0.2 і 7д >= +100%': (om >= 0.2) & (r7 >= 1)}
        h, l, cv, fr = (df[k].values.astype(np.float64) for k in ('h', 'l', 'c', 'fr'))
        for k, m in conds.items():
            free = -1
            for i in np.flatnonzero(ok & np.nan_to_num(m, nan=0).astype(bool)):
                if i < free:
                    continue
                free = i + 168
                ev[k].append((s, yi, int(t[i]), [short_out(h, l, cv, fr, i, st, tp, hd) for st, tp, hd in EX]))
        base_rows[(s, yi)] = (ok, h, l, cv, fr, t)
    res = []
    for k, E in ev.items():
        if not E:
            res.append((k, None)); continue
        T = pd.DataFrame([(s, yi, tt) for s, yi, tt, _ in E], columns=['s', 'yi', 't']); V = np.array([v for *_, v in E], float)
        tr = T.yi.values < 2; best = None
        for j in range(len(EX)):
            v = V[tr, j]; g = np.isfinite(v)
            if g.sum() < 40:
                continue
            wk = T.t.values[tr][g] // 168; u, inv = np.unique(wk, return_inverse=True); ws = np.bincount(inv, weights=v[g])
            tw = ws.mean() / (ws.std(ddof=1) / math.sqrt(len(ws))) if len(ws) > 2 and ws.std() > 0 else np.nan
            y0, y1 = np.nanmean(V[T.yi.values == 0, j]), np.nanmean(V[T.yi.values == 1, j])
            row = dict(j=j, n=int(g.sum()), mean=np.nanmean(v) * 100, y0=y0 * 100, y1=y1 * 100, tw=tw)
            if (best is None or tw > best['tw']) and y0 > 0 and y1 > 0 and tw >= 2:
                best = row
        allx = {EXN[j]: round(np.nanmean(V[tr, j]) * 100, 1) for j in range(len(EX))}
        res.append((k, best, len(T), int(tr.sum()), allx, T, V))
    print('\nНАВЧАННЯ (2023-11…2025-10): найкращий вихід за t по тижнях серед тих, де обидва роки в плюсі і t >= 2')
    sel = []
    for r in res:
        if r[1] is None and len(r) == 2:
            print('%-34s подій нема' % r[0]); continue
        k, best, n_all, n_tr, allx, T, V = r
        mx = max(allx.items(), key=lambda kv: kv[1] if kv[1] == kv[1] else -99)
        if best:
            print('%-34s подій %d (навч. %d): %s → %+.2f%% (роки %+.2f / %+.2f), t %.1f' % (k, n_all, n_tr, EXN[best['j']], best['mean'], best['y0'], best['y1'], best['tw']))
            sel.append((k, best, T, V))
        else:
            print('%-34s подій %d (навч. %d): жоден вихід не пройшов; найкращий за середнім %s %+.1f%%' % (k, n_all, n_tr, mx[0], mx[1]))
    pd.to_pickle((res, sel, EX, EXN), '/tmp/pm_train.pkl')
    if os.environ.get('PM2X'):                                  # окрема перевірка одного варіанта (HYPOTHESES.md, PM2X)
        r = [x for x in res if x[0] == 'PM2 30д >= +100%'][0]
        sel = [(r[0], dict(j=EX.index((0.5, 0.3, 720))), r[5], r[6])]
    print('\nПЕРЕВІРКА (останній рік, один раз):')
    for k, best, T, V in sel:
        j = best['j']; te = T.yi.values == 2; v = V[te, j]; g = np.isfinite(v); v = v[g]; tt = T.t.values[te][g]; ss = T.s.values[te][g]
        if len(v) < 3:
            print('%-34s угод %d' % (k, len(v))); continue
        wk = tt // 168; u, inv = np.unique(wk, return_inverse=True); ws = np.bincount(inv, weights=v)
        tw = ws.mean() / (ws.std(ddof=1) / math.sqrt(len(ws))) if len(ws) > 2 and ws.std() > 0 else np.nan
        mid = np.median(tt); h1, h2 = v[tt < mid].mean() * 100, v[tt >= mid].mean() * 100
        st, tp, hd = EX[j]; bas = []                                # «шорт будь-чого» з тим самим виходом у ту саму годину
        for t0 in tt:
            vals = []
            for (s, yi), (ok, h, l, cv, fr, t) in base_rows.items():
                if yi != 2:
                    continue
                i = int(t0 - t[0])
                if 0 <= i < len(t) and ok[i]:
                    x = short_out(h, l, cv, fr, i, st, tp, hd)
                    if x == x:
                        vals.append(x)
            bas.append(np.mean(vals) if vals else np.nan)
        exm = np.nanmean(v - np.array(bas)) * 100
        passed = len(v) >= 30 and v.mean() * 100 >= 2 and tw >= 2 and h1 > 0 and h2 > 0 and exm > 0
        print('%-34s %s: угод %d, %+.2f%% на угоду, плюсових %.0f%%, t по тижнях %.1f, половини %+.2f / %+.2f, надлишок над «шорт будь-чого» %+.2f в.п., найгірша %+.0f%% → %s'
              % (k, EXN[j], len(v), v.mean() * 100, (v > 0).mean() * 100, tw, h1, h2, exm, v.min() * 100, 'ЗАРАХОВАНО' if passed else 'не зараховано'))


if __name__ == '__main__':
    main()
