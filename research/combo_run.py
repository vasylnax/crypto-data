"""Описово: L1 (8 слотів) + паперові CR, PS, LF по місяцях входу, останній рік; кореляції і сумарний портфель. Суми підібрано так, щоб у кожній стратегії в роботі було ~$4,000."""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
import st_lib as S, ws2_search as W


def main():
    X, O, ci, t, yr, tr, te, tix, base = W.prep(); full = tr | te
    ge = lambda f, th: np.nan_to_num(X[f], nan=-np.inf) >= th; le = lambda f, th: np.nan_to_num(X[f], nan=np.inf) <= th
    mon = lambda tt: pd.to_datetime(np.asarray(tt) * 3600, unit='s').strftime('%Y-%m')
    R = {}
    T = pd.read_pickle('/tmp/ws2/l1_port.pkl'); R['L1 лонг ($500 × 8 слотів)'] = (T.r * 500).groupby(mon(T.t.values)).sum()
    for lab, m, side, ex, usd in (('CR шорт ($285)', ge('crowd', 2.873) & ge('loi', 7.1004), -1, (0.5, 0.5, 720), 285), ('PS шорт ($330)', ge('dtop24', 0.2069) & le('snet24', -0.04195) & ge('npump90', 3), -1, (0.5, 0.15, 336), 330),
                                  ('LF лонг ($60)', le('loi', 6.5383) & le('lcap', 8.01) & ge('fsum168', 0.287), 1, (0.5, 1.0, 720), 60)):
        idx = S.dedup_rows(ci, t, np.flatnonzero(full & m), 168); e = S.exit_index(side, *ex); R[lab] = pd.Series(O[side][idx, e].astype(float) * usd).groupby(mon(t[idx])).sum()
    e = S.exit_index(1, 0.5, 1e9, 720); mk = pd.Series(O[1][full, e].astype(float)).groupby(mon(t[full])).mean() * 100
    D = pd.DataFrame(R).fillna(0.0); D = D[(D.index >= '2025-11') & (D.index <= '2026-10')]; D['шорти CR+PS'] = D.iloc[:, 1] + D.iloc[:, 2]; D['L1 + CR + PS'] = D.iloc[:, 0] + D['шорти CR+PS']; D['усі чотири'] = D['L1 + CR + PS'] + D.iloc[:, 3]
    D['альти за 30 діб, %'] = mk.reindex(D.index)
    pd.set_option('display.width', 250); print(D.round(0).to_string())
    print('\nза місяць у середньому, $:'); print(D.iloc[:, :7].mean().round(0).to_string())
    print('\nмісяців у плюсі з %d:' % len(D)); print((D.iloc[:, :7] > 0).sum().to_string())
    print('\nнайгірший місяць, $:'); print(D.iloc[:, :7].min().round(0).to_string())
    print('\nкореляція місячних результатів:'); print(D.iloc[:, [0, 1, 2, 3, 7]].corr().round(2).to_string())
    for c in ('L1 лонг ($500 × 8 слотів)', 'шорти CR+PS', 'L1 + CR + PS', 'усі чотири'):
        v = D[c]; print('%-28s середнє / розкид місяця: %.2f' % (c, v.mean() / v.std()))


if __name__ == '__main__':
    main()
