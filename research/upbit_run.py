"""Старт торгів на Upbit / Coinbase → ф'ючерс Binance. Дані: гілка bt-up (up_collect.py). Гіпотези UP1–UP3, UC1–UC3 і критерії — HYPOTHESES.md (09.12.2026).
Запуск: python3 research/upbit_run.py [шлях до events.npz]; без шляху бере origin/bt-up."""
import io, subprocess, sys
import numpy as np

COST, SLIP, PRE = 0.0025, 0.003, 720


def load(path=None):
    raw = open(path, 'rb').read() if path else subprocess.check_output(['git', 'show', 'origin/bt-up:events.npz'])
    Z = np.load(io.BytesIO(raw)); return {k: Z[k] for k in Z.files}


def trade(K, i0, d, tp, sl, n):
    """Вхід по відкриттю хвилини i0 у бік d (+1 лонг, -1 шорт); стоп раніше за тейк у тій самій хвилині; вихід за часом — по закриттю останньої хвилини."""
    e = K[i0, 0]
    if not np.isfinite(e):
        return np.nan
    last = e
    for k in range(i0, min(i0 + n, len(K))):
        o, h, l, c = K[k, :4]
        if not np.isfinite(c):
            continue
        last = c; bad, good = (l, h) if d > 0 else (h, l)
        if d * (bad / e - 1) <= -sl:
            return -sl - COST - SLIP
        if tp and d * (good / e - 1) >= tp:
            return tp - COST
    return d * (last / e - 1) - COST


def stat(x):
    x = np.asarray(x, float); x = x[np.isfinite(x)]; n = len(x)
    return (n, x.mean() * 100, x.std(ddof=1) / np.sqrt(n) * 100, (x > 0).mean() * 100, np.median(x) * 100) if n > 1 else (n, np.nan, np.nan, np.nan, np.nan)


def line(nm, x, t):
    n, m, se, pos, med = stat(x)
    if n < 2:
        return '  %-44s n=%d' % (nm, n)
    o = np.argsort(t); h = [stat(np.asarray(x)[o[:len(o) // 2]]), stat(np.asarray(x)[o[len(o) // 2:]])]
    return '  %-44s n=%3d  %+.2f%% ± %.2f (t=%+.1f)  медіана %+.2f%%  плюсових %2.0f%%  | половини: %+.2f%% / %+.2f%%' % (nm, n, m, se, m / se if se else 0, med, pos, h[0][1], h[1][1])


def main():
    Z = load(sys.argv[1] if len(sys.argv) > 1 else None); K = Z['k']; t = Z['t']
    print('подій із ф\'ючерсом на Binance: %d (%s)' % (len(t), ', '.join('%s %d' % (e, (Z['exch'] == e).sum()) for e in sorted(set(Z['exch'])))))
    for ex, tag in (('upbit', 'UP'), ('coinbase', 'UC')):
        q = Z['exch'] == ex
        if q.sum() < 2:
            continue
        Kq, tq = K[q], t[q]; print('\n=== %s: %d подій, %s … %s ===' % (ex, q.sum(), np.datetime64(int(tq.min()), 'm').astype('datetime64[D]'), np.datetime64(int(tq.max()), 'm').astype('datetime64[D]')))
        print('ОСНОВНИЙ ТЕСТ. Зарахування: середнє >= +1.0%, t >= 2.5, плюс в обох половинах')
        for nm, x in (('%s1 шорт через 5 хв після старту (15/15/24 год)' % tag, [trade(k, PRE + 5, -1, 0.15, 0.15, 1440) for k in Kq]),
                      ('%s2 шорт через 60 хв після старту' % tag, [trade(k, PRE + 60, -1, 0.15, 0.15, 1440) for k in Kq]),
                      ('%s3 лонг за 60 хв до старту, вихід перед стартом' % tag, [trade(k, PRE - 60, 1, 0, 0.10, 60) for k in Kq])):
            print(line(nm, x, tq)); n, m, se, _, _ = stat(x); o = np.argsort(tq); hv = [stat(np.asarray(x)[o[:len(o) // 2]])[1], stat(np.asarray(x)[o[len(o) // 2:]])[1]]
            print('    → %s' % ('ЗАРАХОВАНО' if n > 1 and m >= 1.0 and m / se >= 2.5 and min(hv) > 0 else 'не зараховано'))
        print('ОПИСОВО (без витрат, без зарахування)')
        o0 = Kq[:, PRE, 0]; c = Kq[:, :, 3]
        for nm, i in (('за 15 хв після старту', 15), ('за 1 год', 60), ('за 4 год', 240), ('за 24 год', 1440), ('за 72 год', 4319)):
            print(line('рух ціни ' + nm, c[:, PRE + i] / o0 - 1, tq))
        print(line('рух за 12 год до старту', c[:, PRE - 1] / Kq[:, 0, 0] - 1, tq)); print(line('рух за 60 хв до старту', c[:, PRE - 1] / c[:, PRE - 61] - 1, tq))
        j3 = np.array([np.nanargmax(k[3:PRE, 3] / k[:PRE - 3, 3] - 1) + 3 if np.isfinite(k[:PRE, 3]).sum() > 100 else 0 for k in Kq]); jump = np.array([k[j, 3] / k[j - 3, 3] - 1 for k, j in zip(Kq, j3)])
        big = jump >= 0.05; print('найбільший 3-хвилинний стрибок за 12 год до старту: медіана %+.1f%%; стрибок >= 5%% був у %d подій із %d; медіанно за %d хв до старту' % (np.median(jump) * 100, big.sum(), len(jump), np.median(PRE - j3[big]) if big.any() else 0))
        if big.sum() > 1:
            print(line('  від стрибка (+1 хв) до старту', np.array([k[PRE - 1, 3] / k[j + 1, 0] - 1 for k, j in zip(Kq[big], j3[big])]), tq[big]))
            print(line('  ті самі події: 24 год після старту', c[big][:, PRE + 1440] / o0[big] - 1, tq[big]))
        run = c[:, PRE - 1] / Kq[:, 0, 0] - 1; r24 = c[:, PRE + 1440] / o0 - 1
        for nm, m in (('перед стартом росла >= 10% за 12 год', run >= 0.10), ('росла менше 10% або падала', run < 0.10)):
            print(line('  24 год після старту, якщо ' + nm, r24[m], tq[m]))


if __name__ == '__main__':
    main()
