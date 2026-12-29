"""UPS (HYPOTHESES.md 29.12.2026): посекундний профіль руху на новинах — що лишається тому, хто заходить із запізненням d секунд.
Дані: гілка bt-ups (ups_collect.py). python3 -I research/ups_run.py /шлях/до/sec.json.gz"""
import gzip, json, sys
import numpy as np

COST, SLIP_STOP, SLIP_IN, STOP, THR = .0025, .003, .003, .10, .015
DELAYS = (.1, .3, .5, 1, 2, 3, 5, 10, 30, 60)


def stat(x):
    x = np.asarray(x, float); x = x[np.isfinite(x)]; n = len(x)
    return (n, x.mean() * 100, x.std(ddof=1) / np.sqrt(n) * 100, (x > 0).mean() * 100, np.median(x) * 100) if n > 1 else (n, np.nan, np.nan, np.nan, np.nan)


def main():
    Z = json.load(gzip.open(sys.argv[1])); step = Z['step']; pre = Z['pre_ms'] // step; N = (Z['pre_ms'] + Z['post_ms']) // step + 1
    for kind, side, nm in (('UP', 1, 'новина про лістинг на Upbit — ЛОНГ'), ('DL', -1, 'оголошення про зняття ф\'ючерса — ШОРТ')):
        R = {d: [] for d in DELAYS}; TT = []; lag = []; mv = {s: [] for s in (1, 3, 10, 60, 300)}; n_all = n_no = n_empty = 0
        for e in Z['ev']:
            if e['k'] != kind:
                continue
            n_all += 1
            if e['n'] < 50:
                n_empty += 1; continue
            i = np.array(e['i']); P = np.full(N, np.nan); H = np.full(N, np.nan); L = np.full(N, np.nan)
            P[i] = e['p']; H[i] = e['h']; L[i] = e['l']
            last = np.where(np.isfinite(P), np.arange(N), -1); last = np.maximum.accumulate(last); ok = last >= 0; Pf = np.full(N, np.nan); Pf[ok] = P[last[ok]]   # остання відома ціна
            a0 = pre - 60_000 // step
            if not np.isfinite(Pf[a0 - 1]):
                n_empty += 1; continue
            ref = Pf[a0 - 1]; lim = a0 + 600_000 // step
            ext = (H if side > 0 else L)[a0:lim]; hit = np.flatnonzero(side * (ext / ref - 1) >= THR)
            if not len(hit):
                n_no += 1; continue
            t0 = a0 + int(hit[0]); TT.append(e['T']); lag.append((t0 - pre) * step / 1000)
            for s in mv:
                j = min(t0 + int(s * 1000 / step), N - 1); mv[s].append(side * (Pf[j] / ref - 1))
            for d in DELAYS:
                j = t0 + int(round(d * 1000 / step)); end = min(j + 1_800_000 // step, N - 1)
                if j >= N - 10 or not np.isfinite(Pf[j]):
                    R[d].append(np.nan); continue
                ent = Pf[j] * (1 + side * SLIP_IN); r = None
                bad = (L if side > 0 else H)[j + 1:end + 1]; adv = side * (bad / ent - 1); st = np.flatnonzero(adv <= -STOP)
                r = (-STOP - COST - SLIP_STOP) if len(st) else side * (Pf[end] / ent - 1) - COST
                R[d].append(r)
        TT = np.array(TT); o = np.argsort(TT); print('\n=== %s: подій %d, без даних %d, без руху >= 1.5%% за 10 хв %d, у розрахунку %d' % (nm, n_all, n_empty, n_no, len(TT)))
        if len(TT) < 4:
            continue
        lag = np.array(lag); print('t0 відносно T: медіана %+.1f с, чверті %+.1f … %+.1f с, 10–90%%: %+.1f … %+.1f с' % (np.median(lag), *np.percentile(lag, [25, 75, 10, 90])))
        print('рух від опорної ціни (медіана): ' + ', '.join('через %g с %+.1f%%' % (s, np.median(v) * 100) for s, v in mv.items()))
        best = None
        for d in DELAYS:
            x = np.array(R[d]); n, m, se, pos, med = stat(x); h = [stat(x[o[:len(o) // 2]])[1], stat(x[o[len(o) // 2:]])[1]]
            okk = m >= 1.0 and m / se >= 2.5 and min(h) > 0
            if okk:
                best = d
            print('  запізнення %5.1f с: n=%3d  %+.2f%% ± %.2f (t=%+.1f)  медіана %+.2f%%  плюсових %2.0f%%  | половини %+.2f%% / %+.2f%%  → %s' % (d, n, m, se, m / se, med, pos, h[0], h[1], 'ЗАРАХОВАНО' if okk else 'ні'))
        print('найбільша затримка, що проходить: %s' % ('%g с' % best if best else 'жодна'))


if __name__ == '__main__':
    main()
