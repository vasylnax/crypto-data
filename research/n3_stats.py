"""Три кандидати WS2 у тому вигляді, як вони йдуть у паперовий облік бота (N3): відсотки на угоду, частки стопів/тейків, тривалість. Описово."""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
from numba import njit
import st_lib as S, ws2_search as W, ws2_deep as Dp


@njit(cache=True)
def kind_one(h, l, c, i, side, stop, tp, hold):
    e = c[i]; N = len(c); end = min(i + hold, N - 1)
    for j in range(i + 1, end + 1):
        if not (h[j] > 0) or not (l[j] > 0):
            continue
        if side > 0:
            if l[j] <= e * (1 - stop):
                return 0, j - i
            if h[j] >= e * (1 + tp):
                return 1, j - i
        else:
            if h[j] >= e * (1 + stop):
                return 0, j - i
            if l[j] <= e * (1 - tp):
                return 1, j - i
    return 2, end - i


def main():
    X, O, ci, t, yr, tr, te, tix, base = W.prep(); full = tr | te; names = S.all_names(); half = np.searchsorted(Dp.HB, t, side='right')
    ge = lambda f, th: np.nan_to_num(X[f], nan=-np.inf) >= th; le = lambda f, th: np.nan_to_num(X[f], nan=np.inf) <= th
    R = [('CR шорт «натовп у лонгах»', ge('crowd', 2.873) & ge('loi', 7.1004), -1, 0.5, 0.5, 720),
         ('PS шорт «серійний памп, який продають на споті»', ge('dtop24', 0.2069) & le('snet24', -0.04195) & ge('npump90', 3), -1, 0.5, 0.15, 336),
         ('LF лонг «малий OI + підвищений фандинг»', le('loi', 6.5383) & le('lcap', 8.01) & ge('fsum168', 0.287), 1, 0.5, 1.0, 720)]
    for lab, m, side, st, tp, hd in R:
        idx = S.dedup_rows(ci, t, np.flatnonzero(full & m), 168); e = S.exit_index(side, st, tp, hd); v = O[side][idx, e].astype(float); x = v - base[side][tix[idx], e]
        K = np.zeros(len(idx), np.int64); Dd = np.zeros(len(idx))
        for c_, g in pd.DataFrame({'ci': ci[idx], 't': t[idx], 'k': np.arange(len(idx))}).groupby('ci'):
            df = S.load_st(names[c_]); df = df.loc[:df.c.last_valid_index()]; t0 = int(df.index[0]); h, l, c = (df[q].values.astype(np.float64) for q in ('h', 'l', 'c'))
            for tt, k in zip(g.t.values, g.k.values):
                K[k], Dd[k] = kind_one(h, l, c, int(tt) - t0, side, st, tp, hd)
        print('\n' + lab + ' | ' + S.exit_names(side)[e])
        for pl, pm in (('усі три роки', np.ones(len(idx), bool)), ('навчання 11.2023–10.2025', yr[idx] < 2), ('перевірка 11.2025–11.2026', yr[idx] == 2), ('останнє піврічя 05–11.2026', half[idx] == 5)):
            if not pm.any():
                continue
            a = v[pm]; k = K[pm]
            print('  %-28s %5d угод | на угоду %+6.2f%% | медіана %+6.2f%% | плюсових %2.0f%% | стоп %2.0f%% (у середньому %+.1f%%) | тейк %2.0f%% (%+.1f%%) | за часом %2.0f%% (%+.1f%%) | тримає %.1f доби | на тиждень %.1f | надлишок %+.2f в.п.'
                  % (pl, len(a), a.mean() * 100, np.median(a) * 100, (a > 0).mean() * 100, (k == 0).mean() * 100, a[k == 0].mean() * 100 if (k == 0).any() else 0, (k == 1).mean() * 100,
                     a[k == 1].mean() * 100 if (k == 1).any() else 0, (k == 2).mean() * 100, a[k == 2].mean() * 100 if (k == 2).any() else 0, Dd[pm].mean() / 24,
                     len(a) / max((t[idx][pm].max() - t[idx][pm].min()) / 168, 1), x[pm].mean() * 100))
        mon = pd.Series(v[yr[idx] == 2]).groupby(pd.to_datetime(t[idx][yr[idx] == 2] * 3600, unit='s').strftime('%Y-%m')).agg(['sum', 'count'])
        print('  перевірка по місяцях входу, сума %% (угод): ' + ' '.join('%s:%+.0f(%d)' % (k[2:], r['sum'] * 100, r['count']) for k, r in mon.iterrows()) + ' | місяців у плюсі %d з %d' % ((mon['sum'] > 0).sum(), len(mon)))


if __name__ == '__main__':
    main()
