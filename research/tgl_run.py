"""TGL (HYPOTHESES.md 29.12.2026): запізнення публічних Telegram-каналів щодо початку руху ціни на новині про лістинг на Upbit.
python3 -I research/tgl_run.py /шлях/sec.json.gz /шлях/msgs.json.gz /шлях/tick.json   (tick.json: {символ ф'ючерса: тикер на Upbit})"""
import gzip, json, re, sys
from datetime import datetime
import numpy as np

COST, SLIP_STOP, SLIP_IN, STOP, THR = .0025, .003, .003, .10, .015


def main():
    Z = json.load(gzip.open(sys.argv[1])); M = json.load(gzip.open(sys.argv[2])); TK = json.load(open(sys.argv[3]))
    step = Z['step']; pre = Z['pre_ms'] // step; N = (Z['pre_ms'] + Z['post_ms']) // step + 1; EV = []
    for e in Z['ev']:
        if e['k'] != 'UP' or e['n'] < 50:
            continue
        i = np.array(e['i']); P = np.full(N, np.nan); H = np.full(N, np.nan); L = np.full(N, np.nan); P[i] = e['p']; H[i] = e['h']; L[i] = e['l']
        last = np.where(np.isfinite(P), np.arange(N), -1); last = np.maximum.accumulate(last); ok = last >= 0; Pf = np.full(N, np.nan); Pf[ok] = P[last[ok]]
        a0 = pre - 60_000 // step
        if not np.isfinite(Pf[a0 - 1]):
            continue
        ref = Pf[a0 - 1]; hit = np.flatnonzero(H[a0:a0 + 600_000 // step] / ref - 1 >= THR)
        if not len(hit):
            continue
        t0 = a0 + int(hit[0]); EV.append(dict(s=e['s'], tk=TK.get(e['s'], e['s'].replace('USDT', '')), t0ms=e['T'] - Z['pre_ms'] + t0 * step, t0=t0, Pf=Pf, L=L, yr=datetime.utcfromtimestamp(e['T'] / 1000).year))
    print('подій UPS: %d (2024: %d, 2025: %d, 2026: %d)' % (len(EV), *[sum(1 for e in EV if e['yr'] == y) for y in (2024, 2025, 2026)]))

    def trade(e, d_s):
        j = e['t0'] + int(round(d_s * 1000 / step))
        if j < 0 or j >= N - 10 or not np.isfinite(e['Pf'][j]):
            return np.nan
        end = min(j + 1_800_000 // step, N - 1); ent = e['Pf'][j] * (1 + SLIP_IN); st = np.flatnonzero(e['L'][j + 1:end + 1] / ent - 1 <= -STOP)
        return (-STOP - COST - SLIP_STOP) if len(st) else e['Pf'][end] / ent - 1 - COST

    for ch, msgs in M.items():
        if not msgs:
            print('\n=== @%s: повідомлень немає (канал недоступний або порожній)' % ch); continue
        ts = np.array([datetime.fromisoformat(m[1]).timestamp() * 1000 for m in msgs]); tx = [m[2] for m in msgs]
        print('\n=== @%s: повідомлень %d, %s … %s' % (ch, len(msgs), msgs[0][1][:10], msgs[-1][1][:10]))
        lag = []; rr = []; yrs = []; ex = []; cover = 0
        for e in EV:
            if e['t0ms'] < ts.min() - 600_000 or e['t0ms'] > ts.max():
                continue
            cover += 1; pat = re.compile(r'(?<![A-Za-z0-9])%s(?![A-Za-z0-9])' % re.escape(e['tk']))
            c = [k for k in np.flatnonzero((ts >= e['t0ms'] - 120_000) & (ts <= e['t0ms'] + 600_000)) if pat.search(tx[k])]
            if not c:
                continue
            k = c[0]; d = (ts[k] + 500 + 300 - e['t0ms']) / 1000; lag.append(d); rr.append(trade(e, d)); yrs.append(e['yr'])
            if len(ex) < 4:
                ex.append('%s %+.1f с «%s»' % (e['tk'], d, tx[k][:70]))
        lag = np.array(lag); rr = np.array(rr); yrs = np.array(yrs)
        print('подій у межах історії каналу %d, знайдено з тикером %d' % (cover, len(lag)))
        if len(lag) < 3:
            continue
        print('запізнення: медіана %+.1f с, чверті %+.1f … %+.1f с, 10–90%%: %+.1f … %+.1f с | <= 1 с: %.0f%%, <= 3 с: %.0f%%, <= 5 с: %.0f%%, <= 10 с: %.0f%% | раніше за початок руху (< 0): %.0f%%' % (
            np.median(lag), *np.percentile(lag, [25, 75, 10, 90]), *[(lag <= x).mean() * 100 for x in (1, 3, 5, 10)], (lag < 0).mean() * 100))
        g = np.isfinite(rr)
        print('вхід у момент повідомлення + 0.8 с: n=%d, середнє %+.2f%% ± %.2f, медіана %+.2f%%, плюсових %.0f%% | 2026: %+.2f%% (n=%d)' % (
            g.sum(), rr[g].mean() * 100, rr[g].std(ddof=1) / np.sqrt(g.sum()) * 100, np.median(rr[g]) * 100, (rr[g] > 0).mean() * 100, rr[g & (yrs == 2026)].mean() * 100 if (g & (yrs == 2026)).any() else np.nan, (g & (yrs == 2026)).sum()))
        okk = len(lag) >= 20 and np.median(lag) <= 2 and (lag <= 3).mean() >= .7
        print('умова «джерело годиться» (>= 20 подій, медіана <= 2 с, >= 70%% у межах 3 с): %s' % ('ТАК' if okk else 'ні'))
        print('приклади: ' + ' | '.join(ex))


if __name__ == '__main__':
    main()
