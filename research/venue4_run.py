"""VN4 (HYPOTHESES.md 10.12.2026): додаткові сигнали S1b на ф'ючерсах Gate, яких у цю годину нема на Binance.
Правило як у бота: остання ставка від −0.15% до −0.05%, OI за 24 год >= +15%, ціна за 24 год >= 0, обіг за 24 год >= $3 млн, OI < $11 млн;
лімітка +2% протягом 6 год, стоп 8, тейк 12, 72 год (годинні свічки Gate), фандинг Gate, пауза 24 год після виходу.
Дані — гілка bt-gate (venue_collect.py gate). Запуск: python3 research/venue4_run.py [каталог із gate.json.gz]"""
import bisect, glob, gzip, json, os, re, subprocess, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
import bth_lib as L
from venue_run import hourly, stat, COST_BN, TAKER_BN

HS = 3600


def load(src=None):
    raw = open(os.path.join(src, 'gate.json.gz'), 'rb').read() if src else subprocess.check_output(['git', 'show', 'origin/bt-gate:gate.json.gz'])
    return json.loads(gzip.decompress(raw))


def binance_hours():
    B = {}
    for fn in glob.glob('/tmp/bth_local/*.npz'):
        df = L.load(fn); q = df.index[df.qv.values > 0]
        if len(q):
            B[os.path.basename(fn)[:-4]] = (int(q[0]), int(q[-1]))
    return B


def bn_names(base):
    out = [base + 'USDT', '1000' + base + 'USDT', '1000000' + base + 'USDT', '1M' + base + 'USDT', '10000' + base + 'USDT']
    m = re.match(r'^(1000000|10000|1000|1M)(.+)$', base)
    if m:
        out.append(m.group(2) + 'USDT')
    return out


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else None
    G = load(src); B = binance_hours(); END = max(b for _, b in B.values())

    def on_bn(base, t):
        for s in bn_names(base):
            if s in B and B[s][0] <= t <= (B[s][1] if B[s][1] < END - 2 else 10 ** 9):
                return True
        return False

    rows = []; seen = 0
    for n, e in G['coins'].items():
        if 's' not in e or not e['c'] or not e['f'] or not e['s']:
            continue
        seen += 1; base = n[:-5]
        try:
            tk = float((G['meta'].get(n) or {}).get('taker_fee_rate'))
        except Exception:  # noqa: BLE001
            continue
        cost = COST_BN + 2 * (tk - TAKER_BN)
        C = {x[0] // HS: x for x in e['c'] if x[4]}
        cc = {h: (x[2], x[3], x[4]) for h, x in C.items()}
        F = sorted(x for x in e['f'] if x[1] is not None); fts = [x[0] for x in F]
        S = sorted(x for x in e['s'] if x[1] is not None); sts = [x[0] for x in S]

        def at(ts_list, rows_, T, maxage):
            i = bisect.bisect_right(ts_list, T) - 1
            return rows_[i] if i >= 0 and T - ts_list[i] <= maxage else None

        free = -1
        for t in sorted(C):
            if t < free:
                continue
            T = (t + 1) * HS
            fr = at(fts, F, T, 8 * HS + 60)
            if not fr or not (-0.0015 <= fr[1] <= -0.0005):
                continue
            p24 = C.get(t - 24)
            if not p24 or C[t][4] < p24[4]:
                continue
            qv = sum((C[q][5] or 0) for q in range(t - 23, t + 1) if q in C)
            if qv < 3e6:
                continue
            s1, s0 = at(sts, S, T, 2 * HS), at(sts, S, T - 24 * HS, 2 * HS)
            if not s1 or not s0 or not s0[1] or s1[1] / s0[1] - 1 < 0.15 or not s1[2] or s1[2] >= 11e6:
                continue
            o = hourly(cc, t, C[t][4], F, cost)
            if o is None:
                continue
            res, filled, ke = o
            free = ke + 24 if filled else t + 7
            rows.append(dict(coin=n, t=t, bn=on_bn(base, t), res=res, filled=filled, f=fr[1], oiusd=s1[2], qv24=qv, cost=cost))
    R = pd.DataFrame(rows)
    print('монет Gate з OI-історією: %d; сигналів: %d (на монетах без Binance %d, з Binance %d)' % (seen, len(R), (~R.bn).sum(), R.bn.sum()))
    for lab, m in (('VN4 монети, яких нема на Binance', ~R.bn), ('(перевірка) ті самі сигнали на монетах, що є на Binance', R.bn)):
        X = R[m & R.filled]
        n, mu, se, tt, h1, h2 = stat(X.res, X.t)
        weeks = (R.t.max() - R.t.min()) / 168 if len(R) else 1
        ok = lab.startswith('VN4') and n >= 50 and mu >= 0.30 and tt >= 2 and h1 > 0 and h2 > 0
        print('%s: сигналів %d (%.1f на тиждень), налилось %d; на угоду %+.2f%% ± %.2f (t %.1f), плюсових %.0f%%; половини %+.2f / %+.2f; медіана OI $%.1f млн, обігу $%.1f млн%s'
              % (lab, m.sum(), m.sum() / weeks, n, mu, se, tt, (X.res > 0).mean() * 100 if n else 0, h1, h2, X.oiusd.median() / 1e6 if n else 0, X.qv24.median() / 1e6 if n else 0,
                 (' → ЗАРАХОВАНО' if ok else ' → не зараховано') if lab.startswith('VN4') else ''))
    D = pd.read_csv('research/replay/v2_trades.csv'); D = D[(D.kind != 'nofill') & (D.t >= R.t.min()) & (D.t <= R.t.max())]
    print('для порівняння: v2 на Binance за той самий період — %d угод, на угоду %+.2f%% (хвилинна модель)' % (len(D), D.res_bn.mean() * 100))
    R.to_pickle('/tmp/venue4_res.pkl')


if __name__ == '__main__':
    main()
