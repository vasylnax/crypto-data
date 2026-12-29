"""UPL (HYPOTHESES.md 29.12.2026): лонг у момент новини про лістинг на Upbit — вхід через k хвилин після початку стрибка. python3 research/upl_run.py"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import upbit_run as U

PRE = U.PRE


def main():
    Z = U.load(); q = Z['exch'] == 'upbit'; K = Z['k'][q]; t = Z['t'][q]; ev = []
    for i, k in enumerate(K):
        c = k[:PRE, 3]
        if np.isfinite(c).sum() < 100:
            continue
        j = int(np.nanargmax(c[3:] / c[:-3] - 1)) + 3; jump = c[j] / c[j - 3] - 1
        if not jump >= .05:
            continue
        a = next((m for m in (j - 2, j - 1, j) if c[m] / c[m - 1] - 1 >= .02), j - 2)
        if a > PRE - 30:
            continue
        ev.append((i, a, jump))
    idx = np.array([e[0] for e in ev]); A = np.array([e[1] for e in ev]); J = np.array([e[2] for e in ev]); tt = t[idx]
    print('подій Upbit %d; зі стрибком >= 5%% не пізніше ніж за 30 хв до старту: %d; стрибок: медіана %+.1f%%, середнє %+.1f%%; медіанно за %d хв до старту' % (len(K), len(ev), np.median(J) * 100, J.mean() * 100, np.median(PRE - A)))
    f1 = np.array([K[i][a, 3] / K[i][a, 0] - 1 for i, a in zip(idx, A)]); mx1 = np.array([K[i][a, 1] / K[i][a, 0] - 1 for i, a in zip(idx, A)])
    print('перша хвилина руху: закриття %+.1f%% (медіана), максимум хвилини %+.1f%%; частка 3-хв стрибка, зроблена в першій хвилині: медіана %.0f%%' % (np.median(f1) * 100, np.median(mx1) * 100, np.median(f1 / J) * 100))
    up = np.array([np.nanmax(K[i][a + 1:a + 31, 1]) / K[i][a + 1, 0] - 1 for i, a in zip(idx, A)]); dn = np.array([np.nanmin(K[i][a + 1:a + 31, 2]) / K[i][a + 1, 0] - 1 for i, a in zip(idx, A)])
    print('від відкриття хвилини a+1 за 30 хв: найвища точка %+.1f%% (медіана), найнижча %+.1f%% (медіана); найнижча <= -10%% у %.0f%% подій' % (np.median(up) * 100, np.median(dn) * 100, (dn <= -.10).mean() * 100))
    for ex in ('E30', 'EST'):
        print('\nвихід %s, стоп 10%%:' % ('через 30 хв' if ex == 'E30' else 'за хвилину до старту на Upbit'))
        for k in (0, 1, 2, 3, 5, 10):
            x = [U.trade(K[i], a + k, 1, 0, .10, 30 if ex == 'E30' else max(PRE - (a + k), 1)) for i, a in zip(idx, A)]
            n, m, se, pos, med = U.stat(x); o = np.argsort(tt); hv = [U.stat(np.asarray(x)[o[:len(o) // 2]])[1], U.stat(np.asarray(x)[o[len(o) // 2:]])[1]]
            ok = k >= 1 and m >= 1.0 and m / se >= 2.5 and min(hv) > 0
            print(U.line('k = %d хв%s' % (k, ' (до руху, недосяжно)' if k == 0 else ''), x, tt) + ('' if k == 0 else '  → ' + ('ЗАРАХОВАНО' if ok else 'ні')))


if __name__ == '__main__':
    main()
