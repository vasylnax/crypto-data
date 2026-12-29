"""TGM (HYPOTHESES.md 29.12.2026): лонг ф'ючерса Binance за повідомленням офіційного каналу Upbit про нову пару — без відбору за рухом ціни.
Дані: гілка bt-tgm (ups_collect.py з research/tgm_events.json). python3 -I research/tgm_run.py /шлях/sec.json.gz"""
import gzip, json, sys
from datetime import datetime, timezone
import numpy as np

COST, SLIP_STOP, SLIP_IN, STOP = .0025, .003, .003, .10
DELAYS = (1, 2, 3, 5, 10, 30)


def stat(x):
    x = np.asarray(x, float); x = x[np.isfinite(x)]; n = len(x)
    return (n, x.mean() * 100, x.std(ddof=1) / np.sqrt(n) * 100, (x > 0).mean() * 100, np.median(x) * 100) if n > 1 else (n, np.nan, np.nan, np.nan, np.nan)


def main():
    Z = json.load(gzip.open(sys.argv[1])); step = Z['step']; pre = Z['pre_ms'] // step; N = (Z['pre_ms'] + Z['post_ms']) // step + 1
    R = {d: [] for d in DELAYS}; MV = {d: [] for d in DELAYS}; TT = []; KRW = []; NM = []; n_all = n_no = 0; pk = []
    for e in Z['ev']:
        n_all += 1
        if e['n'] < 50:
            n_no += 1; continue
        i = np.array(e['i']); P = np.full(N, np.nan); L = np.full(N, np.nan); H = np.full(N, np.nan); P[i] = e['p']; L[i] = e['l']; H[i] = e['h']
        last = np.where(np.isfinite(P), np.arange(N), -1); last = np.maximum.accumulate(last); ok = last >= 0; Pf = np.full(N, np.nan); Pf[ok] = P[last[ok]]
        r0 = pre - 10_000 // step
        if not np.isfinite(Pf[r0]):
            n_no += 1; continue
        ref = Pf[r0]; TT.append(e['T']); KRW.append(bool(e.get('krw'))); NM.append(e.get('tk') or e['s'])
        pk.append(np.nanmax(H[pre:pre + 600_000 // step]) / ref - 1)
        for d in DELAYS:
            j = pre + int(d * 1000 / step); end = min(j + 1_800_000 // step, N - 1); ent = Pf[j] * (1 + SLIP_IN); st = np.flatnonzero(L[j + 1:end + 1] / ent - 1 <= -STOP)
            R[d].append((-STOP - COST - SLIP_STOP) if len(st) else Pf[end] / ent - 1 - COST); MV[d].append(Pf[j] / ref - 1)
    TT = np.array(TT); KRW = np.array(KRW); o = np.argsort(TT); yr = np.array([datetime.fromtimestamp(t / 1000, timezone.utc).year for t in TT]); pk = np.array(pk)
    print('повідомлень про нові пари %d; без ф\'ючерса Binance / без даних %d; у розрахунку %d (з KRW %d, без KRW %d); %s … %s' % (n_all, n_no, len(TT), KRW.sum(), (~KRW).sum(),
          datetime.fromtimestamp(TT.min() / 1000, timezone.utc).date(), datetime.fromtimestamp(TT.max() / 1000, timezone.utc).date()))
    print('найвища точка за 10 хв після повідомлення проти ціни за 10 с до нього: медіана %+.1f%%; >= +5%% у %.0f%% подій (з KRW: медіана %+.1f%%, >= +5%% у %.0f%%; без KRW: медіана %+.1f%%)' % (
        np.median(pk) * 100, (pk >= .05).mean() * 100, np.median(pk[KRW]) * 100, (pk[KRW] >= .05).mean() * 100, np.median(pk[~KRW]) * 100 if (~KRW).any() else np.nan))
    for d in DELAYS:
        x = np.array(R[d]); n, m, se, pos, med = stat(x); h = [stat(x[o[:len(o) // 2]])[1], stat(x[o[len(o) // 2:]])[1]]; s = np.sort(x)[::-1]
        okk = m >= 1.0 and m / se >= 2.5 and min(h) > 0
        print('T + %2d с%s: n=%3d  %+.2f%% ± %.2f (t=%+.1f)  медіана %+.2f%%  плюсових %2.0f%%  стопів %2.0f%% | половини %+.2f%% / %+.2f%% | без 5 найкращих %+.2f%% | KRW %+.2f%% (%d), без KRW %+.2f%% (%d) | 2025 %+.2f%% (%d), 2026 %+.2f%% (%d) | уже зроблено руху на вході: медіана %+.1f%%%s' % (
            d, ' (ОСНОВНИЙ)' if d == 2 else '', n, m, se, m / se, med, pos, (x <= -STOP).mean() * 100, h[0], h[1], s[5:].mean() * 100, x[KRW].mean() * 100, KRW.sum(), x[~KRW].mean() * 100 if (~KRW).any() else np.nan, (~KRW).sum(),
            x[yr == 2025].mean() * 100, (yr == 2025).sum(), x[yr == 2026].mean() * 100, (yr == 2026).sum(), np.median(MV[d]) * 100, ('  → ' + ('ЗАРАХОВАНО' if okk else 'не зараховано')) if d == 2 else ''))
    x = np.array(R[2]); k = np.argsort(-x)
    print('найкращі (T + 2 с): ' + ', '.join('%s %+.0f%%' % (NM[i], x[i] * 100) for i in k[:6]) + ' | найгірші: ' + ', '.join('%s %+.0f%%' % (NM[i], x[i] * 100) for i in k[-4:]))
    q = np.array([(x[(TT >= a) & (TT < b)].sum() * 100, ((TT >= a) & (TT < b)).sum()) for a, b in zip(np.linspace(TT.min(), TT.max() + 1, 5)[:-1], np.linspace(TT.min(), TT.max() + 1, 5)[1:])])
    print('сума %% за чвертями періоду (T + 2 с): ' + ' | '.join('%+.0f%% (%d подій)' % (a, b) for a, b in q))


if __name__ == '__main__':
    main()
