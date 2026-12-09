"""Сплеск ліквідацій → що далі. Дані: гілка bt-liq (liq_collect.py). Гіпотези LA, LB, LA', LB' і критерії — HYPOTHESES.md (09.12.2026).
Запуск: python3 research/liqb_run.py [шлях до events.npz]; без шляху бере origin/bt-liq."""
import io, subprocess, sys
import numpy as np

COST, SLIP = 0.0025, 0.003
HALF = (np.datetime64('2024-01-01') - np.datetime64('1970-01-01')) // np.timedelta64(1, 'D')


def load(path=None):
    raw = open(path, 'rb').read() if path else subprocess.check_output(['git', 'show', 'origin/bt-liq:events.npz'])
    Z = np.load(io.BytesIO(raw)); return {k: Z[k] for k in Z.files}


def trade(f, d, tp, sl, n):
    """Угода по хвилинних свічках f[240,4] (open, high, low, close) у бік d (+1 лонг, -1 шорт): вхід по відкриттю першої хвилини; стоп раніше за тейк у тій самій хвилині."""
    e = f[0, 0]
    for k in range(n):
        o, h, l, c = f[k]
        if not np.isfinite(c):
            continue
        lo, hi = (l, h) if d > 0 else (h, l)                      # lo — рух проти нас, hi — за нас
        if d * (lo / e - 1) <= -sl:
            return -sl - COST - SLIP
        if d * (hi / e - 1) >= tp:
            return tp - COST
    c = f[:n, 3]; c = c[np.isfinite(c)]
    return d * (c[-1] / e - 1) - COST if len(c) else np.nan


def stat(x, day):
    x = np.asarray(x, float); ok = np.isfinite(x); x, day = x[ok], np.asarray(day)[ok]; n = len(x)
    if n < 2:
        return n, np.nan, np.nan, np.nan
    m = x.mean(); se = np.sqrt(sum(((x[day == g] - m).sum()) ** 2 for g in np.unique(day))) / n      # події одного дня залежні — похибка за днями
    return n, m * 100, se * 100, (x > 0).mean() * 100


def line(nm, x, day):
    n, m, se, pos = stat(x, day)
    if n < 2:
        return '  %-46s n=%d' % (nm, n)
    h = [stat(np.asarray(x)[q], np.asarray(day)[q]) for q in (np.asarray(day) < HALF, np.asarray(day) >= HALF)]
    return '  %-46s n=%4d  %+.2f%% ± %.2f (t=%+.1f)  плюсових %2.0f%%  | 2021–23: %s  2024–26: %s' % (nm, n, m, se, m / se if se else 0, pos, *('%+.2f%% (n=%d)' % (a[1], a[0]) if a[0] > 1 else '—' for a in h))


def main():
    Z = load(sys.argv[1] if len(sys.argv) > 1 else None); n = len(Z['t']); day = (Z['t'] // 1440).astype(int); tot = Z['L'] + Z['S']; ls = Z['L'] / tot
    print('подій %d (як у сенсорі агента: %d; слабших: %d), днів %d' % (n, (Z['tier'] == 1).sum(), (Z['tier'] == 0).sum(), len(np.unique(day))))
    R = {}
    for nm, d in (('L', 1), ('S', -1)):                           # результат лонга й шорта на кожній події для трьох виходів
        R[nm] = {'X1': np.array([trade(f, d, 0.03, 0.03, 60) for f in Z['f']]), 'X2': np.array([trade(f, d, 0.06, 0.06, 240) for f in Z['f']]),
                 'X3': d * (Z['hc'][:, 23] / Z['f'][:, 0, 0] - 1) - COST}
    A = Z['tier'] == 1; LL = ls >= 0.7; SS = ls <= 0.3
    print('\nОСНОВНИЙ ТЕСТ (події як у сенсорі агента). Зарахування: X2 середнє >= +0.40%, t >= 3, плюс в обох половинах')
    for nm, q, side in (('LA  змив лонгів → ЛОНГ', A & LL, 'L'), ("LA' змив лонгів → ШОРТ", A & LL, 'S'), ('LB  сквіз шортів → ШОРТ', A & SS, 'S'), ("LB' сквіз шортів → ЛОНГ", A & SS, 'L')):
        print(nm, '(подій %d)' % q.sum())
        for x in ('X1', 'X2', 'X3'):
            print(line({'X1': 'X1 тейк 3 / стоп 3 / 60 хв', 'X2': 'X2 тейк 6 / стоп 6 / 240 хв', 'X3': 'X3 без стопа, 24 год'}[x], R[side][x][q], day[q]))
        n2, m2, se2, _ = stat(R[side]['X2'][q], day[q]); h = [stat(R[side]['X2'][q & hq], day[q & hq])[1] for hq in (day < HALF, day >= HALF)]
        print('  → %s' % ('ЗАРАХОВАНО' if n2 > 1 and m2 >= 0.4 and m2 / se2 >= 3 and min(h) > 0 else 'не зараховано'))
    print('\nОПИСОВО (без зарахування), вихід X2; ліва цифра — у бік відскоку/згасання (LA, LB)')
    sh = tot / np.maximum(Z['vol'], 1); mv = Z['p15']
    for nm, q, side in (('змив лонгів → лонг', LL, 'L'), ('сквіз шортів → шорт', SS, 'S')):
        print(nm)
        for lab, c in (('сплеск >= 1% обсягу доби', A & (sh >= 0.01)), ('сплеск 0.4–1%', A & (sh < 0.01)), ('слабкий сплеск (поріг $50 тис. / 0.1%)', Z['tier'] == 0),
                       ('монета з обсягом < $50 млн', A & (Z['vol'] < 5e7)), ('монета з обсягом >= $50 млн', A & (Z['vol'] >= 5e7)),
                       ('за 15 хв до події рух >= 5% у бік ліквідацій', A & ((mv <= -0.05) if side == 'L' else (mv >= 0.05))), ('рух за 15 хв менший за 2%', A & (np.abs(mv) < 0.02)),
                       ('змішаний сплеск (жодна сторона не має 70%)', None)):
            if c is None:
                continue
            print(line(lab, R[side]['X2'][q & c], day[q & c]))
    mix = A & ~LL & ~SS; print('змішані сплески: лонг'); print(line('X2', R['L']['X2'][mix], day[mix]))
    b = Z['bc']; adj = (Z['hc'][:, 23] / Z['px'] - 1) - (b[:, 3] / b[:, 0] - 1)
    print('\nрух монети за 24 год мінус біткоїн (без витрат): після змиву лонгів'); print(line('', adj[A & LL], day[A & LL])); print('після сквізу шортів'); print(line('', adj[A & SS], day[A & SS]))


if __name__ == '__main__':
    main()
