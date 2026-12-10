"""Широкий пошук стратегії з нуля (HYPOTHESES.md 10.12.2026, протокол записано до розрахунку).
python3 research/search_run.py build   — панель ознак і результатів виходів для всіх монето-годин -> /tmp/panel.npz
python3 research/search_run.py search  — перебір правил на навчанні (2023-11…2025-10) -> /tmp/search_train.pkl, відбір 20
python3 research/search_run.py test    — відкрити останній рік для відібраних і v2"""
import glob, math, os, sys, time; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
from numba import njit
import bth_lib as L

DIRS = [('/tmp/bth_y3', 0), ('/tmp/bth_y2', 1), ('/tmp/bth_local', 2)]
T_Y2, T_L = 1730419200 // 3600, 1761955200 // 3600              # 01.11.2024, 01.11.2025 (UTC), години
SKIP = {'BTCUSDT', 'ETHUSDT', 'USDCUSDT', 'BTCDOMUSDT', 'FDUSDUSDT', 'TUSDUSDT', 'USDPUSDT', 'EURUSDT'}
COST, SLIP = 0.0025, 0.003
EXITS = [(0.08, 0.12, 72), (0.05, 0.10, 24), (0.12, 0.20, 72), (0.20, 0.40, 168), (0.5, 1e9, 24), (0.5, 1e9, 72), (0.15, 0.15, 24), (0.10, 1e9, 168)]   # 1e9 = справді без тейка (раніше 10.0 = тейк +1000% ловив гноти в лонгах)
XN = ['X1 8/12/72г', 'X2 5/10/24г', 'X3 12/20/72г', 'X4 20/40/168г', 'X5 час 24г', 'X6 час 72г', 'X7 15/15/24г', 'X8 стоп10/168г']
FEAT = ['r1', 'r4', 'r24', 'r72', 'r168', 'oi4', 'oi24', 'oi72', 'f', 'fmin72', 'crowd', 'dcrowd24', 'toppos', 'dtop24', 'fnet24', 'snet24', 'vrel',
        'from_lo90', 'dist_hi168', 'rng24', 'loi', 'lqv', 'basis', 'age', 'btc24', 'mkt24']
FN = {'r1': 'ціна за 1 год', 'r4': 'ціна за 4 год', 'r24': 'ціна за 24 год', 'r72': 'ціна за 72 год', 'r168': 'ціна за 7 діб', 'oi4': 'OI за 4 год', 'oi24': 'OI за 24 год',
      'oi72': 'OI за 72 год', 'f': 'фандинг, %', 'fmin72': 'мін. фандинг за 72 год, %', 'crowd': 'натовп: лонг/шорт рахунків', 'dcrowd24': 'натовп: зміна за 24 год',
      'toppos': 'топи: лонг/шорт позицій', 'dtop24': 'топи: зміна за 24 год', 'fnet24': 'потік тейкерів ф\'ючерс', 'snet24': 'потік тейкерів спот', 'vrel': 'обсяг / тижневий',
      'from_lo90': 'від мінімуму 90 днів', 'dist_hi168': 'від максимуму 7 днів', 'rng24': 'розмах за 24 год', 'loi': 'log10 OI $', 'lqv': 'log10 обіг 24 год $',
      'basis': 'базис ф\'ючерс/спот', 'age': 'вік лістингу, год', 'btc24': 'біткоїн за 24 год', 'mkt24': 'ринок (медіана) за 24 год'}
OUT = '/tmp/panel.npz'


@njit(cache=True)
def outcomes(h, l, c, fr, rows, side, stop, tp, hold):
    n = len(rows); out = np.full(n, np.nan, np.float32); N = len(c)
    for k in range(n):
        i = rows[k]; e = c[i]
        if not (e > 0) or i + hold + 1 >= N:
            continue
        pn = np.nan; je = -1; tm = False
        for j in range(i + 1, i + hold + 1):
            hj = h[j]; lj = l[j]
            if not (hj > 0) or not (lj > 0):
                continue
            if side < 0:
                if hj >= e * (1 + stop):
                    pn = -stop - SLIP; je = j; break
                if lj <= e * (1 - tp):
                    pn = tp; je = j; break
            else:
                if lj <= e * (1 - stop):
                    pn = -stop - SLIP; je = j; break
                if hj >= e * (1 + tp):
                    pn = tp; je = j; break
        if je < 0:
            je = i + hold; tm = True
            q = je
            while q > i and not (c[q] > 0):
                q -= 1
            if q == i:
                continue
            pn = side * (c[q] / e - 1)
        fs = 0.0
        for q in range(i + 2, min(je + (2 if tm else 1), N)):
            fs += fr[q]
        r = pn - COST - side * fs
        out[k] = max(r, -0.5)
    return out


def r_(c, n):
    return c / c.shift(n) - 1


def build():
    t0 = time.time(); cols = {k: [] for k in FEAT}; OUTC = []; META = []; names = []
    for d, yi in DIRS:
        files = sorted(glob.glob(d + '/*.npz'))
        B = L.load(d + '/BTCUSDT.npz'); full = pd.RangeIndex(int(B.index.min()), int(B.index.max()) + 1)
        btc24 = r_(B.c.reindex(full), 24)
        R24 = {}
        for fn in files:                                                        # прохід 1: медіанний рух ринку
            s = os.path.basename(fn)[:-4]
            if s in SKIP:
                continue
            try:
                df = L.load(fn)
            except Exception:  # noqa: BLE001
                continue
            R24[s] = r_(df.c.reindex(full), 24).values.astype(np.float32)
        mkt24 = pd.Series(np.nanmedian(np.vstack(list(R24.values())), axis=0), index=full); del R24
        lo, hi = {0: (0, T_Y2), 1: (T_Y2, T_L), 2: (T_L, 10 ** 9)}[yi]
        for fn in files:
            s = os.path.basename(fn)[:-4]
            if s in SKIP:
                continue
            try:
                df = L.load(fn)
            except Exception:  # noqa: BLE001
                continue
            ix = pd.RangeIndex(int(df.index.min()), int(df.index.max()) + 1)
            df = df.reindex(ix); df['fr'] = df.fr.fillna(0.0); df['flast'] = df.flast.ffill()
            if df.c.notna().sum() < 24 * 14:
                continue
            F = L.feats(df)
            F['oi72'] = df.oi / df.oi.shift(72) - 1
            F['dist_hi168'] = df.c / df.h.rolling(168, min_periods=48).max() - 1
            F['rng24'] = df.h.rolling(24, min_periods=18).max() / df.l.rolling(24, min_periods=18).min() - 1
            F['loi'] = np.log10((df.oi * df.c).clip(lower=1))
            F['lqv'] = np.log10(F.qv24.clip(lower=1))
            F['basis'] = df.c / df.sc - 1
            qv = df.qv.fillna(0).values; first = int(np.argmax(qv > 0)) if (qv > 0).any() else 0
            age = np.arange(len(df), dtype=float) - first
            F['age'] = age if first > 48 else np.nan
            F['btc24'] = btc24.reindex(ix).values; F['mkt24'] = mkt24.reindex(ix).values
            t = ix.values
            keep = (t >= lo) & (t < hi) & (F.qv24.values >= 3e6) & np.isfinite(df.c.values)
            if yi == 2:
                keep &= t <= t.max() - 170
            rows = np.flatnonzero(keep)
            if not len(rows):
                continue
            h, l, c, fr = (df[k].values.astype(np.float64) for k in ('h', 'l', 'c', 'fr'))
            O = np.empty((len(rows), 16), np.float32)
            for k, (st, tp, hd) in enumerate(EXITS):
                O[:, k] = outcomes(h, l, c, fr, rows, -1, st, tp, hd)
                O[:, 8 + k] = outcomes(h, l, c, fr, rows, 1, st, tp, hd)
            OUTC.append(O)
            for k in FEAT:
                cols[k].append(F[k].values[rows].astype(np.float32))
            ci = len(names); names.append(s)
            META.append(np.column_stack([np.full(len(rows), ci, np.int32), t[rows].astype(np.int32), np.full(len(rows), yi, np.int32)]))
        print(d, 'готово', round(time.time() - t0), 'с', flush=True)
    X = {k: np.concatenate(v) for k, v in cols.items()}; M = np.concatenate(META); O = np.concatenate(OUTC)
    np.savez(OUT, O=O, M=M, names=np.array(names), **X)
    print('рядків', len(M), 'монет', len(set(names)), 'сек', round(time.time() - t0))


@njit(cache=True)
def dedup(idx, ci, t, gap):
    keep = np.zeros(len(idx), np.bool_); lc = -1; lt = -10 ** 9
    for k in range(len(idx)):
        i = idx[k]
        if ci[i] != lc or t[i] >= lt + gap:
            keep[k] = True; lc = ci[i]; lt = t[i]
    return idx[keep]


def panel():
    Z = np.load(OUT); X = {k: Z[k] for k in FEAT}
    return X, Z['O'], Z['M'], Z['names']


def stats(vals, t, yi):
    """vals: n x m. Повертає середнє, середнє по роках 0/1/2, t по днях, n."""
    n = len(vals); day = (t // 24); u, inv = np.unique(day, return_inverse=True)
    out = []
    for j in range(vals.shape[1]):
        v = vals[:, j].astype(np.float64); g = np.isfinite(v)                # кілька рядків без виходу (кінець даних) — пропускаю, а не гублю все правило
        ds = np.bincount(inv[g], weights=v[g], minlength=len(u)); ds = ds[np.bincount(inv[g], minlength=len(u)) > 0]; nd = len(ds)
        tt = ds.mean() / (ds.std(ddof=1) / math.sqrt(nd)) if nd > 2 and ds.std() > 0 else np.nan
        ym = [v[g & (yi == y)].mean() if (g & (yi == y)).any() else np.nan for y in (0, 1, 2)]
        out.append((v[g].mean(), ym[0], ym[1], ym[2], tt, int(g.sum())))
    return out


def conditions(X, tr):
    C = []
    for k in FEAT:
        x = X[k][tr]
        if k == 'age':
            for a in (24, 72, 168, 720):
                C.append((k, '<=', float(a)))
            continue
        q = np.nanquantile(x, [0.05, 0.10, 0.20, 0.80, 0.90, 0.95])
        seen = set()
        for p, thr in zip((5, 10, 20, 80, 90, 95), q):
            op = '<=' if p < 50 else '>='
            key = (op, round(float(thr), 6))
            if key in seen:
                continue
            seen.add(key); C.append((k, op, float(thr)))
    return C


def cmask(X, c, rows):
    x = X[c[0]][rows]
    return (x <= c[2]) if c[1] == '<=' else (x >= c[2])


def cname(c):
    v = c[2]
    s = ('%.3g' % v) if abs(v) >= 0.001 or v == 0 else '%.2e' % v
    return '%s %s %s' % (FN[c[0]], '≤' if c[1] == '<=' else '≥', s)


def search():
    t0 = time.time(); X, O, M, names = panel()
    tr = np.flatnonzero(M[:, 2] < 2); ci, tt, yy = M[:, 0], M[:, 1], M[:, 2]
    C = conditions(X, tr); print('умов', len(C), flush=True)
    CM = [cmask(X, c, tr) for c in C]
    rules = [(a,) for a in range(len(C))] + [(a, b) for a in range(len(C)) for b in range(a + 1, len(C)) if C[a][0] != C[b][0]]
    print('правил', len(rules), flush=True); res = []
    for r_i, r in enumerate(rules):
        m = CM[r[0]] if len(r) == 1 else (CM[r[0]] & CM[r[1]])
        idx = tr[np.flatnonzero(m)]
        if len(idx) < 200:
            continue
        idx = dedup(idx, ci, tt, 72)
        if len(idx) < 200:
            continue
        st = stats(O[idx], tt[idx], yy[idx])
        for j, (mu, y0, y1, y2, tval, n) in enumerate(st):
            res.append((r_i, j, n, mu, y0, y1, tval))
        if r_i % 2000 == 0:
            print(r_i, round(time.time() - t0), 'с', flush=True)
    R = pd.DataFrame(res, columns=['rule', 'x', 'n', 'mean', 'y0', 'y1', 't'])
    pd.to_pickle((R, C, rules), '/tmp/search_train.pkl')
    ok = R[(R.n >= 200) & (R['mean'] >= 0.006) & (R.y0 >= 0.003) & (R.y1 >= 0.003) & (R.t >= 3)]
    print('перевірено комбінацій (правило × бік × вихід) з >= 200 угод: %d; пройшли відбір на навчанні: %d (правил %d)' % (len(R), len(ok), ok.rule.nunique()))
    best = ok.sort_values('t', ascending=False).drop_duplicates('rule')
    sel = []; sets = []
    for _, b in best.iterrows():
        r = rules[int(b.rule)]
        m = CM[r[0]] if len(r) == 1 else (CM[r[0]] & CM[r[1]])
        idx = set(dedup(tr[np.flatnonzero(m)], ci, tt, 72).tolist())
        side = int(b.x) // 8
        if any(len(idx & s2) > 0.5 * min(len(idx), len(s2)) and sd == side for s2, sd in sets):
            continue
        sets.append((idx, side)); sel.append(b)
        if len(sel) == 20:
            break
    S = pd.DataFrame(sel); S['name'] = [' & '.join(cname(C[a]) for a in rules[int(r)]) for r in S.rule]
    S['side'] = ['ШОРТ' if int(x) < 8 else 'ЛОНГ' for x in S.x]; S['exit'] = [XN[int(x) % 8] for x in S.x]
    pd.to_pickle(S, '/tmp/search_sel.pkl')
    pd.set_option('display.width', 250); pd.set_option('display.max_colwidth', 90)
    print(S[['side', 'name', 'exit', 'n', 'mean', 'y0', 'y1', 't']].assign(mean=S['mean'] * 100, y0=S.y0 * 100, y1=S.y1 * 100).round(2).to_string(index=False))
    print('сек', round(time.time() - t0))


@njit(cache=True)
def holds(h, l, c, rows, side, stop, tp, hold):
    out = np.full(len(rows), np.nan, np.float32)
    for k in range(len(rows)):
        i = rows[k]; e = c[i]; je = i + hold
        for j in range(i + 1, min(i + hold + 1, len(c))):
            if not (h[j] > 0) or not (l[j] > 0):
                continue
            if (side < 0 and (h[j] >= e * (1 + stop) or l[j] <= e * (1 - tp))) or (side > 0 and (l[j] <= e * (1 - stop) or h[j] >= e * (1 + tp))):
                je = j; break
        out[k] = je - i
    return out


def avg_hold(names, M, idx, side, ex):
    st, tp, hd = EXITS[ex]; hs = []
    by = {}
    for i in idx:
        by.setdefault(int(M[i, 0]), []).append(int(M[i, 1]))
    for c_i, ts in by.items():
        d = DIRS[int(M[np.flatnonzero(M[:, 0] == c_i)[0], 2])][0]
        df = L.load(d + '/' + str(names[c_i]) + '.npz'); ix = pd.RangeIndex(int(df.index.min()), int(df.index.max()) + 1); df = df.reindex(ix)
        rows = np.array([t - ix[0] for t in ts])
        hs.append(holds(df.h.values.astype(np.float64), df.l.values.astype(np.float64), df.c.values.astype(np.float64), rows, side, st, tp, hd))
    return float(np.nanmean(np.concatenate(hs)))


def test():
    X, O, M, names = panel(); R, C, rules = pd.read_pickle('/tmp/search_train.pkl'); S = pd.read_pickle('/tmp/search_sel.pkl')
    te = np.flatnonzero(M[:, 2] == 2); ci, tt, yy = M[:, 0], M[:, 1], M[:, 2]
    weeks = (tt[te].max() - tt[te].min()) / 168; mid = np.median(tt[te])

    def ev(m, x):
        idx = dedup(te[np.flatnonzero(m)], ci, tt, 72); v = O[idx, x].astype(np.float64)
        if len(idx) < 3:
            return idx, dict(n=len(idx))
        day = tt[idx] // 24; u, inv = np.unique(day, return_inverse=True); ds = np.bincount(inv, weights=v)
        tv = ds.mean() / (ds.std(ddof=1) / math.sqrt(len(ds))) if len(ds) > 2 and ds.std() > 0 else np.nan
        side = -1 if x < 8 else 1; hd = avg_hold(names, M, idx, side, x % 8); cap = 8 * 168 / hd
        nw = len(idx) / weeks
        return idx, dict(n=len(idx), days=len(ds), mean=v.mean() * 100, t=tv, h1=v[tt[idx] < mid].mean() * 100, h2=v[tt[idx] >= mid].mean() * 100,
                         win=(v > 0).mean() * 100, per_week=nw, hold=hd, usd_week=v.mean() * 1000 * min(nw, cap))
    v2m = (X['f'][te] <= -0.05) & (X['f'][te] >= -0.15) & (X['oi24'][te] >= 0.15) & (X['r24'][te] >= 0) & (X['loi'][te] < math.log10(11e6))
    v2i, v2 = ev(v2m, 0); v2s = set(v2i.tolist())
    print('v2 у цьому рушії (вхід по ринку, X1): %s' % {k: round(v, 2) for k, v in v2.items()})
    rows = []
    for _, b in S.iterrows():
        r = rules[int(b.rule)]
        m = cmask(X, C[r[0]], te) if len(r) == 1 else (cmask(X, C[r[0]], te) & cmask(X, C[r[1]], te))
        idx, d = ev(m, int(b.x))
        ok = d['n'] >= 100 and d.get('mean', -9) >= 0.5 and d.get('t', 0) >= 2 and d.get('h1', -1) > 0 and d.get('h2', -1) > 0
        ov = len(set(idx.tolist()) & v2s) / max(1, len(idx))
        rows.append(dict(side=b.side, name=b['name'], exit=b.exit, train=round(b['mean'] * 100, 2), **{k: round(v, 2) for k, v in d.items()}, v2_overlap=round(ov * 100), ok='ТАК' if ok else '',
                         better=('ТАК' if ok and d['usd_week'] > v2['usd_week'] else '')))
    T = pd.DataFrame(rows); pd.to_pickle((T, v2), '/tmp/search_test.pkl')
    pd.set_option('display.width', 300); pd.set_option('display.max_colwidth', 80); pd.set_option('display.max_columns', 30)
    print(T.to_string(index=False))


if __name__ == '__main__':
    {'build': build, 'search': search, 'test': test}[sys.argv[1]]()
