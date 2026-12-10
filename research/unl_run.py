"""UNL (HYPOTHESES.md 10.12.2026): шорт перед розблокуванням токенів. Дані: гілка bt-unl (DefiLlama emissions), погодинні дані Binance."""
import ast, glob, json, os, sys, pickle; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import numpy as np, pandas as pd
from numba import njit
import bth_lib as L
from search_run import DIRS, SKIP, T_L
from tt_run import TRADFI
from oml_run import tweek

UNL = '/tmp/unl/e'; DAY = 86400; COST, SLIP, STOP = 0.0025, 0.003, 0.30
WINS = {'D-7→D+3': (-6, 4), 'D-3→D+1': (-2, 2), 'D-1→D+7': (0, 8)}
if os.environ.get('UNL2'):
    WINS = {'D-30→D-1': (-29, 0), 'D-14→D-1': (-13, 0), 'D-7→D+3': (-6, 4)}      # межі в днях від початку дня розблокування (закриття дня D−7 = початок D−6)
INSIDER = {'insiders', 'privateSale', 'privatesale', 'team', 'investors'}


def lit(x):
    if isinstance(x, (dict, list)):
        return x
    try:
        return ast.literal_eval(x)
    except Exception:  # noqa: BLE001
        try:
            return json.loads(x)
        except Exception:  # noqa: BLE001
            return None


def events():
    out = []
    for fn in glob.glob(UNL + '/*.json'):
        try:
            d = json.load(open(fn))
        except Exception:  # noqa: BLE001
            continue
        gid = d.get('gecko_id'); meta = lit(d.get('metadata')) or {}
        if not gid or not isinstance(meta, dict):
            continue
        series = (d.get('documentedData') or {}).get('data') or []
        if not series:
            continue
        ts_all = sorted({p['timestamp'] for s in series for p in s['data']})
        cum = pd.DataFrame({s['label']: pd.Series({p['timestamp']: p.get('unlocked') or 0 for p in s['data']}) for s in series}).reindex(ts_all).ffill().fillna(0).sum(axis=1)
        for ev in meta.get('events') or []:
            if ev.get('unlockType') != 'cliff':
                continue
            t = int(ev.get('timestamp') or 0); n = sum(float(x or 0) for x in (ev.get('noOfTokens') or []))
            if t <= 0 or n <= 0:
                continue
            before = cum[cum.index < t - 3600]
            base = float(before.iloc[-1]) if len(before) else 0.0
            if base <= 0:
                continue
            out.append(dict(gid=gid, t=t, tokens=n, pct=n / base, cat=str(ev.get('category') or ''), proto=d.get('name')))
    E = pd.DataFrame(out)
    # кілька подій одного дня — разом
    E['day'] = E.t // DAY * DAY
    E = E.groupby(['gid', 'day'], as_index=False).agg(pct=('pct', 'sum'), tokens=('tokens', 'sum'), cat=('cat', lambda c: '+'.join(sorted(set(c)))), proto=('proto', 'first'))
    return E


def mapping(gids):
    """gecko_id -> символ Binance (за тікером CoinGecko і збігом ціни з останньою ціною в наших даних)."""
    cg = json.load(open('/tmp/cg.json')); byid = {r[0]: r for r in cg}
    last = {}
    for d, yi in DIRS:
        for fn in glob.glob(d + '/*.npz'):
            s = os.path.basename(fn)[:-4]
            if s in SKIP or s in TRADFI:
                continue
            last.setdefault(s, fn)
    out = {}
    for g in gids:
        r = byid.get(g)
        if not r:
            continue
        sym = str(r[1]).upper()
        for pre, mult in (('', 1), ('1000', 1000), ('1000000', 1e6), ('1M', 1e6), ('10000', 1e4)):
            s = pre + sym + 'USDT'
            if s in last:
                out[g] = (s, mult, r[2]); break
    return out, last


@njit
def short_win(h, c, P, i, j, cost, slip, stop):
    e = c[i]
    if not (e > 0):
        return np.nan
    st = e * (1 + stop)
    for k in range(i + 1, j + 1):
        if h[k] >= st:
            return -stop - slip - cost + (P[k + 1] - P[i + 2] if k + 1 > i + 2 else 0.0)
    q = j
    while q > i and not (c[q] > 0):
        q -= 1
    if q == i:
        return np.nan
    return 1 - c[q] / e - cost + (P[j + 2] - P[i + 2])


def main():
    E = events(); print('розблокувань (разових, днів з подіями):', len(E), '| токенів:', E.gid.nunique())
    M, files = mapping(E.gid.unique()); E = E[E.gid.isin(M)].copy(); E['sym'] = E.gid.map(lambda g: M[g][0])
    print('з ф\'ючерсом Binance:', len(E), 'подій,', E.sym.nunique(), 'монет')
    # погодинні дані всіх монет (для угод і для «шорт будь-чого»)
    H = {}
    for d, yi in DIRS:
        for fn in sorted(glob.glob(d + '/*.npz')):
            s = os.path.basename(fn)[:-4]
            if s in SKIP or s in TRADFI:
                continue
            try:
                df = L.load(fn)
            except Exception:  # noqa: BLE001
                continue
            H.setdefault(s, []).append(df[['h', 'c', 'qv', 'fr']])
    A = {}
    for s, parts in H.items():
        df = pd.concat(parts).sort_index(); df = df[~df.index.duplicated(keep='last')]
        df = df.reindex(pd.RangeIndex(int(df.index.min()), int(df.index.max()) + 1)); df['fr'] = df.fr.fillna(0.0)
        A[s] = (int(df.index[0]), np.nan_to_num(df.h.values, nan=0.0), np.nan_to_num(df.c.values, nan=0.0), np.concatenate([[0.0], np.cumsum(df.fr.values)]),
                df.qv.rolling(24).sum().values)
    del H
    base_cache = {}

    def trade(s, ti, tj):
        t0, h, c, P, qv = A[s]; i, j = ti - t0, tj - t0
        if i < 1 or j + 2 >= len(c):
            return np.nan
        return short_win(h, c, P, i, j, COST, SLIP, STOP)

    def base(ti, tj):
        if (ti, tj) in base_cache:
            return base_cache[(ti, tj)]
        v = []
        for s, (t0, h, c, P, qv) in A.items():
            i = ti - t0
            if 1 <= i and tj - t0 + 2 < len(c) and qv[i] >= 3e6:
                x = short_win(h, c, P, i, tj - t0, COST, SLIP, STOP)
                if x == x:
                    v.append(x)
        base_cache[(ti, tj)] = np.mean(v) if v else np.nan
        return base_cache[(ti, tj)]

    rows = []
    for ev in E.itertuples():
        for w, (a, b) in WINS.items():
            ti = (ev.day + a * DAY) // 3600 - 1; tj = (ev.day + b * DAY) // 3600 - 1      # закриття останньої години дня
            t0, h, c, P, qv = A[ev.sym]
            if not (0 <= ti - t0 < len(c)) or qv[ti - t0] != qv[ti - t0] or qv[ti - t0] < 1e6:
                continue
            r = trade(ev.sym, ti, tj)
            if r == r:
                rows.append(dict(sym=ev.sym, day=ev.day, w=w, pct=ev.pct, cat=ev.cat, ins=any(k in ev.cat for k in INSIDER), r=r, b=base(ti, tj), t=ti))
    R = pd.DataFrame(rows); R['x'] = R.r - R.b; R['test'] = R.t >= T_L
    pickle.dump(dict(E=E, R=R), open('/tmp/unl%s.pkl' % ('2' if os.environ.get('UNL2') else ''), 'wb'))

    def st(Z):
        if len(Z) < 3:
            return '%d подій' % len(Z)
        tw = tweek(Z.x.values, Z.t.values); mid = np.median(Z.t)
        return '%3d подій: шорт %+5.2f%% | будь-чого %+5.2f%% | надлишок %+5.2f%% (t %.1f) | половини надлишку %+5.2f / %+5.2f' % (
            len(Z), Z.r.mean() * 100, Z.b.mean() * 100, Z.x.mean() * 100, tw, Z[Z.t < mid].x.mean() * 100, Z[Z.t >= mid].x.mean() * 100)

    for w in WINS:
        Z = R[(R.w == w) & (R.pct >= 0.01)]
        print('\n%s, розблокування >= 1%%:' % w)
        print('  навчання  ', st(Z[~Z.test])); print('  перевірка ', st(Z[Z.test]))
        if w in ('D-7→D+3', 'D-30→D-1', 'D-14→D-1'):
            V = Z[Z.test]; ok = len(V) >= 30 and V.r.mean() > 0 and V.x.mean() > 0 and tweek(V.x.values, V.t.values) >= 2 and all(V[(V.t < np.median(V.t)) == k].x.mean() > 0 for k in (True, False))
            print('  ГОЛОВНЕ → %s' % ('ЗАРАХОВАНО' if ok else 'не зараховано'))
        for lab, m in (('1–3%', (Z.pct < 0.03)), ('3–10%', (Z.pct >= 0.03) & (Z.pct < 0.10)), ('> 10%', Z.pct >= 0.10), ('команда/інвестори', Z.ins), ('інші', ~Z.ins)):
            print('    %-18s %s' % (lab, st(Z[m])))


if __name__ == '__main__':
    main()
