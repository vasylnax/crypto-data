"""NL30 (HYPOTHESES.md 11.12.2026): шорт нових ф'ючерсів на 7–30 діб. Панель WS2."""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import st_lib as S, ws2_search as W

AGES = (24, 72, 168, 720); EX = [(0.5, 1e9, 168), (0.5, 1e9, 336), (0.5, 1e9, 720), (0.5, 0.5, 720), (0.3, 0.5, 720)]


def main():
    X, O, ci, t, yr, tr, te, tix, base = W.prep(); full = tr | te; age = X['age']; tmid = int(np.median(np.unique(t[te]))); best = {}
    print('монет із відомим початком торгів у панелі: %d' % len(set(ci[np.isfinite(age)])))
    for a in AGES:
        m = full & np.isfinite(age) & (age >= a) & (age < a + 6); idx = np.flatnonzero(m)
        for st, tp, hd in EX:
            e = S.exit_index(-1, st, tp, hd); v = O[-1][idx, e].astype(float); x = v - base[-1][tix[idx], e]; y = yr[idx]; q = y < 2
            x0, x1 = x[y == 0].mean() if (y == 0).any() else np.nan, x[y == 1].mean() if (y == 1).any() else np.nan; tx = S.tweek(x[q], t[idx][q]) if q.sum() > 5 else np.nan
            ok = x0 > 0 and x1 > 0 and tx >= 2
            print('  вік %3d год | %-28s навчання %3d угод: %+6.2f%% на угоду, надлишок %+6.2f в.п. (роки %+.1f / %+.1f), t %.1f %s' % (a, S.exit_names(-1)[e], q.sum(), v[q].mean() * 100, x[q].mean() * 100, x0 * 100, x1 * 100, tx, '← відбір' if ok else ''))
            if ok and (a not in best or tx > best[a][0]):
                best[a] = (tx, e, idx)
    print('\nПЕРЕВІРКА (останній рік):' if best else '\nВідбір на навчанні не пройшов жоден варіант — перевірку не відкриваю.')
    for a, (tx, e, idx) in best.items():
        q = yr[idx] == 2; v = O[-1][idx, e].astype(float)[q]; x = v - base[-1][tix[idx], e][q]; tt = t[idx][q]; h1, h2 = v[tt < tmid], v[tt >= tmid]
        ok = len(v) >= 40 and v.mean() >= 0.02 and x.mean() > 0 and S.tweek(x, tt) >= 2 and h1.mean() > 0 and h2.mean() > 0
        print('  вік %3d год | %-28s %3d угод: %+6.2f%% на угоду, надлишок %+6.2f в.п. (t %.1f), половини %+.1f / %+.1f, плюсових %.0f%% → %s'
              % (a, S.exit_names(-1)[e], len(v), v.mean() * 100, x.mean() * 100, S.tweek(x, tt), h1.mean() * 100, h2.mean() * 100, (v > 0).mean() * 100, 'ЗАРАХОВАНО' if ok else 'ні'))


if __name__ == '__main__':
    main()
