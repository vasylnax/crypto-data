"""VN1–VN3 (HYPOTHESES.md 10.12.2026): ті самі шорти v2 на Gate, MEXC, Bitget, OKX, Hyperliquid. Дані — гілка bt-venues (venue_collect.py trades).
Запуск: python3 research/venue_run.py [каталог із *.json.gz]"""
import gzip, io, json, math, os, subprocess, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
import tight_run as TR

HS = 3600; COST_BN, SLIP, TAKER_BN = 0.0025, 0.003, 0.0005
TAKER = {'okx': 0.0005, 'hl': 0.00045}                     # опубліковані базові ставки (OKX Regular, Hyperliquid tier 0), 10.12.2026
VEN = ['gate', 'mexc', 'bitget', 'okx', 'hl']; NAME = {'gate': 'Gate', 'mexc': 'MEXC', 'bitget': 'Bitget', 'okx': 'OKX', 'hl': 'Hyperliquid'}


def load(v, src=None):
    if src:
        raw = open(os.path.join(src, v + '.json.gz'), 'rb').read()
    else:
        raw = subprocess.check_output(['git', 'show', 'origin/bt-venues:%s.json.gz' % v])
    return json.loads(gzip.decompress(raw))


def taker(v, J, n):
    if v in TAKER:
        return TAKER[v]
    m = J['meta'].get(n) or {}
    x = m.get('taker_fee_rate') if v == 'gate' else m.get('takerFeeRate')
    try:
        return float(x)
    except Exception:  # noqa: BLE001
        return None


def fund_sum(F, a, b):
    """Сума ставок із часом виплати в (a, b]; None, якщо ряд не покриває вікно."""
    if not F:
        return None
    ts = np.array([x[0] for x in F]); r = np.array([x[1] or 0.0 for x in F])
    gap = np.median(np.diff(ts)) if len(ts) > 2 else 8 * HS
    if ts[0] > a + gap + 60 or ts[-1] < b - gap - 60:
        return None
    return float(r[(ts > a) & (ts <= b)].sum())


def last_rate(F, a):
    """Остання виплачена до моменту a ставка, на годину."""
    if not F:
        return None
    ts = [x[0] for x in F if x[0] <= a]
    if len(ts) < 2:
        return None
    i = len(ts) - 1; gap = max(1, round((ts[i] - ts[i - 1]) / HS))
    return F[i][1] / gap if a - ts[i] <= 8 * HS + 60 else None


def hourly(c, t, ref, F, cost):
    """Шорт v2 на годинних свічках: лімітка ref*1.02 у годинах t+1..t+6, стоп 8 / тейк 12 / 72 год (стоп і тейк в одній годині — стоп).
    c: {година: (h, l, c)}. Повертає (результат, налилось?, година виходу) або None, якщо даних замало."""
    if sum(1 for q in range(t, t + 80) if q in c) < 70:
        return None
    L = ref * 1.02; kf = None
    for q in range(t + 1, t + 7):
        x = c.get(q)
        if x and x[0] >= L:
            kf = q; break
    if kf is None:
        return 0.0, False, t + 6
    S, T = L * 1.08, L * 0.88; pn = None; kind = 'time'; ke = kf + 72
    if c[kf][0] >= S:
        pn, kind, ke = -0.08, 'stop', kf
    else:
        for q in range(kf + 1, kf + 73):
            x = c.get(q)
            if not x:
                continue
            if x[0] >= S:
                pn, kind, ke = -0.08, 'stop', q; break
            if x[1] <= T:
                pn, kind, ke = 0.12, 'tp', q; break
    if pn is None:
        last = max((q for q in range(kf, kf + 73) if q in c), default=kf); pn = 1 - c[last][2] / L; ke = last
    a = kf * HS + HS // 2; b = ke * HS + (HS if kind == 'time' else HS // 2)
    f = fund_sum(F, a, b)
    if f is None:
        return None
    return pn - cost - (SLIP if kind == 'stop' else 0) + f, True, ke


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else None
    D = pd.read_csv('research/replay/v2_trades.csv'); D = D[D.kind != 'nofill'].reset_index(drop=True)
    T3 = pd.read_pickle('/tmp/trades3y.pkl'); YI = {(r.sym, int(r.t)): int(r.yi) for r in T3[(T3.S1b == 1) & (T3.oiusd < 11e6)].itertuples()}
    D['a'] = (D.t + 1) * HS + D.kf * 60; D['b'] = (D.t + 1) * HS + D.ke * 60
    BN = {}

    def bn(s, t):
        if (s, t) not in BN:
            H = TR.hy(s, YI.get((s, t), 2)); q = H[(H.index >= t - 2) & (H.index <= t + 80)]
            fr = H.fr[(H.index >= t - 30) & (H.index <= t + 80)]
            F = [[int(i) * HS, float(x)] for i, x in fr.items() if x != 0]
            BN[(s, t)] = ({int(i): (float(r.h), float(r.l), float(r.c)) for i, r in q.iterrows()}, F)
        return BN[(s, t)]

    out = {}; lines = []
    for v in VEN:
        try:
            J = load(v, src)
        except Exception as e:  # noqa: BLE001
            print(v, 'нема даних', e); continue
        rows = []
        for i, r in D.iterrows():
            e = J['trades'].get('%s|%d' % (r.sym, r.t))
            if not e:
                continue
            n = e['n']; tk = taker(v, J, n)
            if tk is None:
                continue
            cost = COST_BN + 2 * (tk - TAKER_BN)
            F = e.get('f') if 'f' in e else J['fund'].get(n)
            F = sorted([x for x in (F or []) if x[1] is not None])
            f1 = fund_sum(F, r.a, r.b)
            res1 = r.pn - cost - (SLIP if r.kind == 'stop' else 0) + f1 if f1 is not None else np.nan
            res2 = b2 = np.nan; fill2 = fillb = np.nan
            if e.get('k') is not None and e.get('c'):
                sc = 10 ** e['k']; cc = {x[0] // HS: (x[2] / sc, x[3] / sc, x[4] / sc) for x in e['c'] if x[2] and x[3] and x[4]}
                ref = cc.get(int(r.t), (0, 0, 0))[2]
                if ref:
                    o = hourly(cc, int(r.t), ref, F, cost)
                    cb, Fb = bn(r.sym, int(r.t)); ob = hourly(cb, int(r.t), r.px, Fb, COST_BN)
                    if o is not None and ob is not None:
                        res2, fill2 = o[:2]; b2, fillb = ob[:2]
            rows.append(dict(i=i, sym=r.sym, t=int(r.t), ok=e.get('k') is not None, n=n, cost=cost, f_x=f1, res1=res1, res_bn=r.res_bn, f_bn=r.f_bn,
                             last_x=last_rate(F, r.a), res2=res2, b2=b2, fill2=fill2, fillb=fillb))
        R = pd.DataFrame(rows); out[v] = R
        if R.empty:
            print(v, 'жодної угоди'); continue
        lines.append(report(v, R, J))
    vn3(D, out, bn)
    pd.to_pickle(out, '/tmp/venue_res.pkl')


def stat(d, t):
    d = np.asarray(d, float); t = np.asarray(t); n = len(d)
    if n < 3:
        return n, np.nan, np.nan, np.nan, np.nan, np.nan
    se = d.std(ddof=1) / math.sqrt(n); med = np.median(t)
    return n, d.mean() * 100, se * 100, d.mean() / se if se > 0 else np.nan, d[t < med].mean() * 100, d[t >= med].mean() * 100


def report(v, R, J):
    tk = R.cost.iloc[0]
    print('\n=== %s: угод зі збігом %d (перевірено ціною %d), комісія туди-назад з проковзуванням %.3f%% (Binance 0.25%%)' % (NAME[v], len(R), R.ok.sum(), tk * 100))
    V1 = R[R.ok & R.res1.notna()]
    n, m, se, tt, h1, h2 = stat(V1.res1 - V1.res_bn, V1.t)
    print('VN1 той самий вихід, фандинг %s: n=%d; %s %+.2f%% проти Binance %+.2f%%; різниця %+.2f ± %.2f в.п. (t %.1f), половини %+.2f / %+.2f; фандинг %s %+.2f%% проти %+.2f%%'
          % (NAME[v], n, NAME[v], V1.res1.mean() * 100, V1.res_bn.mean() * 100, m, se, tt, h1, h2, NAME[v], V1.f_x.mean() * 100, V1.f_bn.mean() * 100))
    if n >= 20:
        q = V1.f_x - V1.f_bn
        print('    фандинг: різниця за угоду медіана %+.3f%%, гірших 10%% угод: %s %+.2f%% / Binance %+.2f%%; частка угод, де %s дешевший: %.0f%%'
              % (q.median() * 100, NAME[v], V1.f_x.quantile(0.1) * 100, V1.f_bn.quantile(0.1) * 100, NAME[v], (q > 0).mean() * 100))
    U = R[~R.ok & R.res1.notna()]
    if len(U):
        n, m, se, tt, h1, h2 = stat(U.res1 - U.res_bn, U.t)
        print('    (описово, без перевірки ціною — старі угоди Hyperliquid) n=%d: різниця %+.2f ± %.2f (t %.1f), половини %+.2f / %+.2f; фандинг %+.2f%% проти %+.2f%%'
              % (n, m, se, tt, h1, h2, U.f_x.mean() * 100, U.f_bn.mean() * 100))
    V2 = R[R.res2.notna()]
    n2, m2, se2, tt2, a2, b2 = stat(V2.res2 - V2.b2, V2.t)
    ok = n2 >= 100 and m2 >= 0.10 and tt2 >= 2.5 and a2 > 0 and b2 > 0 and np.sign(m) == np.sign(m2)
    print('VN2 власні годинні свічки: n=%d; %s %+.2f%% на сигнал (налилось %.0f%%) проти Binance %+.2f%% (налилось %.0f%%); різниця %+.2f ± %.2f (t %.1f), половини %+.2f / %+.2f → %s'
          % (n2, NAME[v], V2.res2.mean() * 100, V2.fill2.mean() * 100, V2.b2.mean() * 100, V2.fillb.mean() * 100, m2, se2, tt2, a2, b2, 'ЗАРАХОВАНО' if ok else 'не зараховано'))
    B = J.get('book') or {}
    if B:
        d = np.array([min(x['d1']) for x in B.values()])
        print('    стакан зараз (монети сигналів за 60 діб, %d шт.): у межах 1%% з тоншого боку медіана $%s, 25%% монет < $%s, частка монет із < $3,000: %.0f%%'
              % (len(d), format(int(np.median(d)), ','), format(int(np.quantile(d, 0.25)), ','), (d < 3000).mean() * 100))
    return v


def vn3(D, out, bn):
    rows = []
    for i, r in D.iterrows():
        cb, Fb = bn(r.sym, int(r.t)); lb = last_rate(Fb, r.a)
        best = ('bn', lb if lb is not None else -9, r.res_bn); alt = 0
        for v, R in out.items():
            if R is None or R.empty:
                continue
            x = R[(R.i == i) & R.ok & R.res1.notna()]
            if x.empty or x.last_x.iloc[0] is None or not np.isfinite(x.last_x.iloc[0]):
                continue
            alt += 1
            if x.last_x.iloc[0] > best[1]:
                best = (v, x.last_x.iloc[0], x.res1.iloc[0])
        if alt:
            rows.append((r.t, best[0], best[2], r.res_bn))
    if not rows:
        print('\nVN3: нема угод'); return
    X = pd.DataFrame(rows, columns=['t', 'v', 'res', 'bn'])
    n, m, se, tt, h1, h2 = stat(X.res - X.bn, X.t)
    ok = n >= 100 and m >= 0.10 and tt >= 2.5 and h1 > 0 and h2 > 0
    print('\nVN3 вибір біржі за останньою ставкою на вході: n=%d; %+.2f%% проти Binance %+.2f%%; різниця %+.2f ± %.2f (t %.1f), половини %+.2f / %+.2f → %s; вибрано: %s'
          % (n, X.res.mean() * 100, X.bn.mean() * 100, m, se, tt, h1, h2, 'ЗАРАХОВАНО' if ok else 'не зараховано', X.v.value_counts().to_dict()))


if __name__ == '__main__':
    main()
