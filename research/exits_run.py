"""Інструменти виходу і входу на сигналах v2 (HYPOTHESES.md, 09.12.2026): трейлінг, беззбиток, часткова фіксація, ширший тейк,
стоп за волатильністю, вхід вище, усереднення. Дані: гілка bt-paths (sig_paths.py) — хвилинні high/low/close відносно ціни сигналу;
фандинг і годинний розмах — /tmp/bth_*. Запуск: python3 research/exits_run.py [каталог із paths_*.npz]"""
import io, os, subprocess, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd

COST, SLIP, BE_LOCK = 0.0025, 0.003, 0.003
FILL_WIN, H72, D7 = 360, 72 * 60, 7 * 1440
T_JULY = 495240                                     # година 01.07.2026


def load(src=None):
    """Список частин (idx, sym, t, px, P[n, NMIN, 3])."""
    if src:
        raw = [open(os.path.join(src, f), 'rb').read() for f in sorted(os.listdir(src)) if f.startswith('paths_')]
    else:
        names = sorted(x for x in subprocess.check_output(['git', 'ls-tree', '--name-only', 'origin/bt-paths']).decode().split() if x.startswith('paths_'))
        raw = [subprocess.check_output(['git', 'show', 'origin/bt-paths:' + f]) for f in names]
    out = []
    for b in raw:
        Z = np.load(io.BytesIO(b)); out.append((Z['idx'], Z['sym'], Z['t'], Z['px'], Z['P'].astype(np.float32)))
    return out


def fill_at(h, L, start=0, end=FILL_WIN):
    hit = np.nonzero(np.nan_to_num(h[start:end], nan=-1) >= L)[0]
    return int(start + hit[0]) if len(hit) else None


def leg(P, L, hold, stop=0.08, tp=0.12, stop_abs=None, tp_abs=None, trail=None, be=None):
    """Частина позиції-шорта, вхід лімітною заявкою на рівні L (відносно ціни сигналу). Повертає (результат ціною, хв входу, хв виходу, вид) або None."""
    h, l, c = P[:, 0], P[:, 1], P[:, 2]
    kf = fill_at(h, L)
    if kf is None:
        return None
    e = L; a, b = kf + 1, min(kf + hold, len(c) - 1) + 1
    hh = np.nan_to_num(h[a:b], nan=-np.inf); ll = np.nan_to_num(l[a:b], nan=np.inf)
    S0 = stop_abs if stop_abs is not None else e * (1 + stop); S = np.full(b - a, S0)
    best_prev = np.minimum.accumulate(np.concatenate([[e], ll[:-1]]))
    if trail:
        act, dist = trail; S = np.where(best_prev <= e * (1 - act), np.minimum(S, best_prev * (1 + dist)), S)
    if be:
        S = np.where(best_prev <= e * (1 - be), np.minimum(S, e * (1 - BE_LOCK)), S)
    T = tp_abs if tp_abs is not None else (e * (1 - tp) if tp else None)
    ks = np.nonzero(hh >= S)[0]; ks = ks[0] if len(ks) else None
    kt = np.nonzero(ll <= T)[0] if T is not None else []; kt = kt[0] if len(kt) else None
    if ks is not None and (kt is None or ks <= kt):
        return 1 - S[ks] / e, kf, a + ks, 'stop'
    if kt is not None:
        return 1 - T / e, kf, a + kt, 'tp'
    cc = c[a:b]; ok = np.nonzero(np.isfinite(cc))[0]
    return (1 - cc[ok[-1]] / e, kf, a + ok[-1], 'time') if len(ok) else None


def averaged(P, w1, w2, add, stop, tp=0.12, trail=None, hold=H72, L1=1.02):
    """Шорт з одним добором: w1 на L1, w2 на L1*(1+add); стоп L1*(1+stop) на всю позицію; тейк/трейлінг від середньої ціни.
    Повертає список частин [(вага, результат ціною, хв входу, хв виходу, вид)] або None."""
    h, l, c = P[:, 0], P[:, 1], P[:, 2]
    kf = fill_at(h, L1)
    if kf is None:
        return None
    e1, e2 = L1, L1 * (1 + add); S = e1 * (1 + stop); k2 = None; best = e1; avg = e1; end = min(kf + hold, len(c) - 1); last = None; out = None
    for k in range(kf + 1, end + 1):
        hk, lk, ck = h[k], l[k], c[k]
        if not np.isfinite(ck):
            continue
        last = k; added_now = False
        stop_lvl = S
        if trail and best <= avg * (1 - trail[0]):
            stop_lvl = min(S, best * (1 + trail[1]))
        if k2 is None and hk >= e2 and e2 < stop_lvl:
            # ціна дійшла до рівня добору раніше, ніж до стопа; після добору відлік трейлінгу починається заново від ціни добору
            k2 = k; added_now = True; avg = (w1 * e1 + w2 * e2) / (w1 + w2); best = e2; stop_lvl = S
        if hk >= stop_lvl:
            out = (stop_lvl, k, 'stop'); break
        if not added_now and tp and lk <= avg * (1 - tp):
            out = (avg * (1 - tp), k, 'tp'); break
        best = min(best, lk)
    if out is None:
        if last is None:
            return None
        out = (c[last], last, 'time')
    px_exit, ke, kind = out
    parts = [(w1, 1 - px_exit / e1, kf, ke, kind)]
    if k2 is not None:
        parts.append((w2, 1 - px_exit / e2, k2, ke, kind))
    return parts


VARIANTS = {
    'B0':  [(1.0, 1.02, H72, dict())],
    'TR1': [(1.0, 1.02, H72, dict(trail=(0.04, 0.04)))],
    'TR2': [(1.0, 1.02, H72, dict(tp=None, trail=(0.06, 0.04)))],
    'TR3': [(1.0, 1.02, D7, dict(tp=None, trail=(0.06, 0.06)))],
    'TR4': [(1.0, 1.02, D7, dict(tp=None, trail=(0.0, 0.08)))],
    'TR5': [(1.0, 1.02, H72, dict(tp=None, trail=(0.08, 0.03)))],
    'BE1': [(1.0, 1.02, H72, dict(be=0.04))],
    'BE2': [(1.0, 1.02, H72, dict(be=0.06))],
    'PT1': [(0.5, 1.02, H72, dict(tp=0.06)), (0.5, 1.02, H72, dict(be=0.06))],
    'PT2': [(0.5, 1.02, D7, dict()), (0.5, 1.02, D7, dict(tp=None, trail=(0.12, 0.05)))],
    'LR1': [(1.0, 1.02, H72, dict(tp=0.20))],
    'LR2': [(1.0, 1.02, H72, dict(tp=None))],
    'VA1': 'atr',
    'EN1': [(1.0, 1.04, H72, dict())],
    'EN2': [(0.5, 1.02, H72, dict(stop_abs=1.02 * 1.08, tp_abs=1.02 * 0.88)), (0.5, 1.05, H72, dict(stop_abs=1.02 * 1.08, tp_abs=1.02 * 0.88))],
    'AV1': ('avg', dict(w1=1.0, w2=1.0, add=0.04, stop=0.08)),
    'AV2': ('avg', dict(w1=1.0, w2=1.0, add=0.06, stop=0.12)),
    'AV3': ('avg', dict(w1=1.0, w2=1.0, add=0.06, stop=0.12, tp=None, trail=(0.04, 0.04))),
    'AV4': ('avg', dict(w1=0.5, w2=0.5, add=0.06, stop=0.12)),
}
NAMES = {'B0': 'чинний: стоп 8, тейк 12, 72 год', 'TR1': 'трейлінг після +4%, 4%, тейк 12', 'TR2': 'трейлінг після +6%, 4%, без тейка', 'TR3': 'трейлінг після +6%, 6%, 7 діб',
         'TR4': 'трейлінг від входу 8%, 7 діб', 'TR5': 'трейлінг після +8%, 3%', 'BE1': 'беззбиток після +4%', 'BE2': 'беззбиток після +6%',
         'PT1': '½ на +6%, решта беззбиток', 'PT2': '½ на +12%, решта трейлінг 5%', 'LR1': 'тейк 20%', 'LR2': 'без тейка, 72 год',
         'VA1': 'стоп за волатильністю', 'EN1': 'лімітка +4%', 'EN2': '½ на +2%, ½ на +5%',
         'AV1': 'добір $1000 на +4%, стоп 8', 'AV2': 'добір $1000 на +6%, стоп 12', 'AV3': 'добір на +6%, трейлінг', 'AV4': 'по $500: +2% і +6%, стоп 12'}


def one_signal(P, s, t, fund, atr):
    """Результат кожного варіанта на один сигнал: {варіант: (результат у частках $1,000, вкладено $ частками, [(годин утримання, вид, вага)])}."""
    out = {}
    for v, spec in VARIANTS.items():
        parts = []
        if spec == 'atr':
            st = float(np.clip(2.5 * atr(s, t), 0.05, 0.15)); spec = [(1.0, 1.02, H72, dict(stop=st, tp=1.5 * st))]
        if isinstance(spec, tuple):
            r = averaged(P, **spec[1]); parts = r or []
        else:
            for w, L, hd, kw in spec:
                r = leg(P, L, hd, **kw)
                if r is not None:
                    parts.append((w,) + r)
        tot = 0.0; dep = 0.0; info = []
        for w, pn, kf, ke, kind in parts:
            f = fund(s, t, t + 1 + kf // 60, t + 1 + ke // 60)
            tot += w * (pn - COST - (SLIP if kind == 'stop' else 0) + f); dep += w; info.append(((ke - kf) / 60, kind, w))
        out[v] = (tot, dep, info)
    return out


def run(data, fund, atr):
    res = {v: [] for v in VARIANTS}; dep = {v: [] for v in VARIANTS}; info = {v: [] for v in VARIANTS}; meta = []
    for idx, sym, t, px, P in data:
        for n in range(len(idx)):
            s, tt = str(sym[n]), int(t[n]); meta.append((int(idx[n]), s, tt)); o = one_signal(P[n], s, tt, fund, atr)
            for v in VARIANTS:
                res[v].append(o[v][0]); dep[v].append(o[v][1]); info[v] += o[v][2]
    return {v: np.array(x) for v, x in res.items()}, {v: np.array(x) for v, x in dep.items()}, info, meta


def report(res, dep, info, meta):
    t = np.array([m[2] for m in meta]); n = len(t); med = np.median(t); new = t >= T_JULY; day = t // 24; base = res['B0']
    bw = pd.Series(base).groupby(day).sum().min(); bsd = base[dep['B0'] > 0].std()
    print('сигналів із хвилинними даними: %d (до 01.07.2026: %d, після: %d); B0: налилось %d, на налиту угоду %+.2f%%' % (n, (~new).sum(), new.sum(), (dep['B0'] > 0).sum(), base[dep['B0'] > 0].mean() * 100))
    rows = []
    for v in VARIANTS:
        x = res[v]; d = x - base; se = d.std(ddof=1) / np.sqrt(n); fl = dep[v] > 0; tr = x[fl]
        h1, h2 = d[t < med].mean(), d[t >= med].mean(); dn = d[new].mean() if new.any() else np.nan; worst = pd.Series(x).groupby(day).sum().min()
        I = info[v]; wsum = sum(w for _, _, w in I) or 1; kinds = {k: sum(w for _, kk, w in I if kk == k) / wsum * 100 for k in ('stop', 'tp', 'time')}
        ok = v != 'B0' and d.mean() * 100 >= 0.15 and se > 0 and d.mean() / se >= 3 and h1 > 0 and h2 > 0 and dn >= 0
        if v.startswith('AV') and v != 'AV4':
            ok = ok and worst >= 1.5 * bw and tr.std() <= 1.5 * bsd
        rows.append((v, NAMES[v], x.mean() * 100, d.mean() * 100 if v != 'B0' else np.nan, se * 100 if v != 'B0' else np.nan, d.mean() / se if v != 'B0' and se > 0 else np.nan,
                     h1 * 100, h2 * 100, dn * 100, x[new].mean() * 100, fl.sum(), tr.mean() * 100, (x[fl] / dep[v][fl]).mean() * 100, (tr > 0).mean() * 100, tr.std() * 100,
                     np.mean([hh for hh, _, _ in I]) if I else np.nan, kinds['stop'], kinds['tp'], kinds['time'], worst * 100, 'ТАК' if ok else ''))
    R = pd.DataFrame(rows, columns=['v', 'опис', 'на сигнал', 'різниця', '±', 't', '1-а пол.', '2-а пол.', 'після 07 різн.', 'після 07 на сигн.', 'налито', 'на угоду', 'на $ вкладений',
                                   'плюс %', 'розкид', 'год', 'стоп %', 'тейк %', 'час %', 'найгірша доба', 'кращий?'])
    pd.set_option('display.width', 300); pd.set_option('display.max_columns', 40); pd.set_option('display.max_colwidth', 32)
    print(R.round(2).to_string(index=False)); return R


def main():
    import tight_run as TR
    data = load(sys.argv[1] if len(sys.argv) > 1 else None)
    T = pd.read_pickle('/tmp/trades3y.pkl'); YI = {(r.sym, int(r.t)): int(r.yi) for r in T[(T.S1b == 1) & (T.oiusd < 11e6)].itertuples()}; cache = {}

    def H(s, t):
        k = (s, YI.get((s, t), 2))
        if k not in cache:
            cache[k] = TR.hy(*k)
        return cache[k]

    def fund(s, t, h0, h1):
        fr = H(s, t).fr; return float(fr[(fr.index > h0) & (fr.index <= h1)].sum())

    def atr(s, t):
        D = H(s, t); q = D[(D.index > t - 24) & (D.index <= t)]
        return float(((q.h - q.l) / q.c).mean()) if len(q) else 0.04
    res, dep, info, meta = run(data, fund, atr); R = report(res, dep, info, meta)
    R.to_csv('/tmp/exits_report.csv', index=False)
    np.savez_compressed('/tmp/exits_res.npz', **{v: res[v] for v in res}, t=np.array([m[2] for m in meta]))


if __name__ == '__main__':
    main()
