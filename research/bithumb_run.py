"""Старт торгів KRW-пари на Bithumb → шорт ф'ючерсу Binance (BH1, BH2; HYPOTHESES.md 09.12.2026). Дані: гілки bt-bithumb і bt-up; фандинг — годинні дані /tmp/bth_*."""
import io, os, subprocess, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd, upbit_run as U, bth_lib as L, warnings; warnings.filterwarnings('ignore')
PRE = 720; DIRS = ('/tmp/bth_y3', '/tmp/bth_y2', '/tmp/bth_local'); _C = {}


def npz(branch):
    Z = np.load(io.BytesIO(subprocess.check_output(['git', 'show', 'origin/%s:events.npz' % branch]))); return {k: Z[k] for k in Z.files}


def hourly(s):
    if s not in _C:
        fs = [L.load('%s/%s.npz' % (d, s)) for d in DIRS if os.path.exists('%s/%s.npz' % (d, s))]
        _C[s] = None if not fs else (lambda D: D[~D.index.duplicated(keep='last')].sort_index())(pd.concat(fs))
    return _C[s]


def short(k, t0, s, off, tp=0.15, sl=0.15, n=1440):
    """Шорт через off хвилин після старту, з фандингом. Повертає результат або nan, якщо даних фандингу немає."""
    i0 = PRE + off; e = k[i0, 0]; res = None; ke = i0
    if not np.isfinite(e):
        return np.nan
    last = e
    for j in range(i0, min(i0 + n, len(k))):
        o, h, l, c = k[j, :4]
        if not np.isfinite(c):
            continue
        last = c; ke = j
        if h / e - 1 >= sl:
            res = -sl - U.COST - U.SLIP; break
        if l / e - 1 <= -tp:
            res = tp - U.COST; break
    if res is None:
        res = 1 - last / e - U.COST
    H = hourly(s)
    if H is None:
        return np.nan
    h0 = (int(t0) + off) // 60; h1 = (int(t0) + (ke - PRE)) // 60
    return res + float(H.fr[(H.index > h0) & (H.index <= h1)].sum())


def main():
    B = npz('bt-bithumb'); Up = npz('bt-up'); q = B['exch'] == 'bithumb'; K, t, sym = B['k'][q], B['t'][q], B['sym'][q]
    ut = {}
    for s, tt, e in zip(Up['sym'], Up['t'], Up['exch']):
        if e == 'upbit':
            ut.setdefault(s, []).append(int(tt))
    solo = np.array([not any(abs(int(tt) - u) <= 7 * 1440 for u in ut.get(s, [])) for s, tt in zip(sym, t)])
    x1 = np.array([short(k, tt, s, 5) for k, tt, s in zip(K, t, sym)]); x2 = np.array([short(k, tt, s, 60) for k, tt, s in zip(K, t, sym)])
    run12 = K[:, PRE - 1, 3] / K[:, 0, 0] - 1
    print('Bithumb: %d подій із ф\'ючерсом; з даними фандингу %d; «лише Bithumb» (без старту на Upbit у межах 7 діб) %d' % (len(t), np.isfinite(x1).sum(), solo.sum()))
    print('ОСНОВНИЙ ТЕСТ (з фандингом). Зарахування: середнє >= +1.0%, t >= 2.5, плюс в обох половинах; для «лише Bithumb» t >= 2')
    for nm, x in (('BH1 шорт через 5 хв, 15/15/24 год', x1), ('BH2 шорт через 60 хв', x2)):
        print(U.line(nm + ' — усі', x, t)); print(U.line(nm + ' — лише Bithumb', x[solo], t[solo])); print(U.line(nm + ' — разом з Upbit у ті самі дні', x[~solo], t[~solo]))
    print('НАТЯК «ріст >= 10% за 12 год до старту» (зарахування: у цій групі BH1 >= +1.5% і більше, ніж в іншій)')
    print(U.line('BH1, ріст >= 10%', x1[run12 >= 0.10], t[run12 >= 0.10])); print(U.line('BH1, ріст менший', x1[run12 < 0.10], t[run12 < 0.10]))
    print(U.line('BH1, лише Bithumb і ріст >= 10%', x1[solo & (run12 >= 0.10)], t[solo & (run12 >= 0.10)])); print(U.line('BH1, лише Bithumb і ріст менший', x1[solo & (run12 < 0.10)], t[solo & (run12 < 0.10)]))
    print('ОПИСОВО (без витрат)'); o0 = K[:, PRE, 0]; c = K[:, :, 3]
    for nm, i in (('за 4 год після старту', 240), ('за 24 год', 1440), ('за 72 год', 4319)):
        print(U.line('рух ціни ' + nm + ' — усі', c[:, PRE + i] / o0 - 1, t)); print(U.line('рух ціни ' + nm + ' — лише Bithumb', c[solo][:, PRE + i] / o0[solo] - 1, t[solo]))
    print(U.line('рух за 12 год до старту — усі', run12, t)); print(U.line('рух за 12 год до старту — лише Bithumb', run12[solo], t[solo]))
    y = np.array([str(np.datetime64(int(v), 'm').astype('datetime64[Y]')) for v in t])
    for yy in sorted(set(y)):
        print(U.line('BH1 рік %s' % yy, x1[y == yy], t[y == yy]))


if __name__ == '__main__':
    main()
