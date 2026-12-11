"""ROB (HYPOTHESES.md 11.12.2026): усі стратегії в одному роботі — одна монета, одна позиція; слоти, застава, результат. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/rob_run.py"""
import os, sys, glob; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
import st_lib as S, l1a_run as A, ws2_search as W, dx_run as DX

CFG = {'L1': dict(usd=750, slots=8, lev=2, side=1), 'v2': dict(usd=1000, slots=8, lev=3, side=-1), 'LF': dict(usd=400, slots=6, lev=1, side=1), 'PS': dict(usd=300, slots=6, lev=1, side=-1), 'CR': dict(usd=300, slots=4, lev=1, side=-1)}
PRIO = ['L1', 'v2', 'LF', 'PS', 'CR']
Y = [('11.2023–10.2024', S.T_Y2 if hasattr(S, 'T_Y2') else 0), ]


def cands():
    if os.path.exists('/tmp/ws3/rob_c.pkl'):
        return pd.read_pickle('/tmp/ws3/rob_c.pkl')
    names = np.array(S.all_names()); rows = []
    H = A.load(); G = H[A.mask(H, om=0.4)]
    for ci, g in G.groupby('ci'):
        t0, (h, l, c), P = DX.paths(int(ci)); tail = bool(g['tail'].iloc[0] > 0)
        for t in g.t.values:
            r, jx = DX.dyn(h, l, c, P, int(t) - t0, 1, 0.30, 1.0, 720, 0, 0, 0, S.COST, S.SLIP, tail)
            if jx >= 0 and np.isfinite(r):
                rows.append(('L1', names[ci], int(t), int(jx + t0), r))
    X, O, ci, t, yr, tr, te, tix, base = W.prep(); full = tr | te
    ge = lambda f, th: np.nan_to_num(X[f], nan=-np.inf) >= th; le = lambda f, th: np.nan_to_num(X[f], nan=np.inf) <= th
    for lab, m, side, (st, tp, hd) in (('CR', ge('crowd', 2.873) & ge('loi', 7.1004), -1, (0.5, 0.5, 720)), ('PS', ge('dtop24', 0.2069) & le('snet24', -0.04195) & ge('npump90', 3), -1, (0.5, 0.15, 336)),
                                         ('LF', le('loi', 6.5383) & le('lcap', 8.01) & ge('fsum168', 0.287), 1, (0.5, 1.0, 720))):
        idx = np.flatnonzero(full & m); tl = X['tail'][idx] > 0                       # без dedup: повтори зніме сам робот (перерва 168 год по монеті)
        for c_ in np.unique(ci[idx]):
            t0, (h, l, c), P = DX.paths(int(c_))
            for k in np.flatnonzero(ci[idx] == c_):
                r, jx = DX.dyn(h, l, c, P, int(t[idx[k]]) - t0, side, st, tp, hd, 0, 0, 0, S.COST, S.SLIP, bool(tl[k]))
                if jx >= 0 and np.isfinite(r):
                    rows.append((lab, names[c_], int(t[idx[k]]), int(jx + t0), r))
    import bth_lib as L
    src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'faith_run.py')).read(); g = {'L': L, 'np': np, 'pd': pd}
    exec(src[src.index('STOP,TP'):src.index("SKIP=(")].replace('out.append((int(t[i]),p,s0-i))', 'out.append((int(t[s0]),p,int(t[j])))'), g); sim = g['sim']
    SKIP = ('BTCUSDT', 'ETHUSDT', 'USDCUSDT', 'BTCDOMUSDT'); main0 = int(L.load('/tmp/bth_local/BTCUSDT.npz').index[0]); ok = set(names)
    for yi, d in enumerate(('/tmp/bth_y3', '/tmp/bth_y2', '/tmp/bth_local')):
        for fn in sorted(glob.glob(d + '/*.npz')):
            sym = os.path.basename(fn)[:-4]
            if sym in SKIP or sym not in ok:
                continue
            try:
                df = L.load(fn)
            except Exception:  # noqa: BLE001
                continue
            if len(df) < 24 * 40:
                continue
            F = L.feats(df); m = pd.Series((F.f <= -0.05) & (F.oi24 >= 0.15) & (F.r24 >= 0) & (F.f >= -0.15) & (F.qv24 > 3e6) & (df.oi * df.c < 1.1e7), index=F.index).fillna(False).values
            if m.any():
                rows += [('v2', sym, x[0], x[2], x[1]) for x in sim(df, m, 'single') if not (yi == 1 and x[0] >= main0)]
    C = pd.DataFrame(rows, columns=['k', 's', 't', 'tx', 'r']); C.to_pickle('/tmp/ws3/rob_c.pkl'); return C


def run(C, use, share=(), seed=0):
    """Робот: одна монета — одна позиція (крім пар зі share), слоти по стратегіях, перерва 168 год по монеті в межах стратегії (v2 — власна)."""
    rng = np.random.default_rng(seed); C = C[C.k.isin(use)].copy(); C['p'] = C.k.map({k: i for i, k in enumerate(PRIO)}); C['u'] = rng.random(len(C)); C = C.sort_values(['t', 'p', 'u'])
    opn = {}; last = {}; n_open = {k: 0 for k in use}; taken = []; skip = {k: dict(slots=0, coin=0, opp=0, cool=0) for k in use}; heap = []
    import heapq
    for k, s, t, tx, r in zip(C.k.values, C.s.values, C.t.values, C.tx.values, C.r.values):
        while heap and heap[0][0] <= t:
            _, s2, k2 = heapq.heappop(heap); opn[s2].remove(k2); n_open[k2] -= 1
            if not opn[s2]:
                del opn[s2]
        if k != 'v2' and t < last.get((k, s), -10 ** 9) + 168:
            skip[k]['cool'] += 1; continue
        held = opn.get(s, [])
        if k in held:
            skip[k]['cool'] += 1; continue
        if held and not (k in share and all(x in share for x in held)):
            skip[k]['opp' if any(CFG[x]['side'] != CFG[k]['side'] for x in held) else 'coin'] += 1; continue
        if n_open[k] >= CFG[k]['slots']:
            skip[k]['slots'] += 1; continue
        opn.setdefault(s, []).append(k); n_open[k] += 1; last[(k, s)] = t; heapq.heappush(heap, (tx, s, k)); taken.append((k, s, t, tx, r))
    return pd.DataFrame(taken, columns=['k', 's', 't', 'tx', 'r']), skip


def report(lab, C, use, share=()):
    outs = [run(C, use, share, sd) for sd in range(5)]; T, skip = outs[0]
    D = lambda y, m: int(pd.Timestamp(y, m, 1).timestamp() // 3600); P = [('11.2023–10.2024', D(2023, 11), D(2024, 11)), ('11.2024–10.2025', D(2024, 11), D(2025, 11)), ('11.2025–12.2026', D(2025, 11), D(2027, 1))]
    print('\n=== %s ===' % lab); print('  %-4s %6s %9s | %-30s | %9s %9s %9s | %9s' % ('', 'угод', 'на угоду', 'пропущено: слоти / монета зайнята / протилежний бік', P[0][0], P[1][0], P[2][0], 'разом $'))
    for k in use:
        g = T[T.k == k]; u = CFG[k]['usd']; sk = skip[k]
        print('  %-4s %6d %+8.2f%% | %5d / %5d / %5d %24s | %+9.0f %+9.0f %+9.0f | %+9.0f' % (k, len(g), g.r.mean() * 100, sk['slots'], sk['coin'], sk['opp'], '', *[g[(g.t >= a) & (g.t < b)].r.sum() * u for _, a, b in P], g.r.sum() * u))
    res = []
    for T, _ in outs:
        T = T.copy(); T['usd'] = T.r * T.k.map(lambda k: CFG[k]['usd']); T['mar'] = T.k.map(lambda k: CFG[k]['usd'] / CFG[k]['lev'])
        mon = T.groupby(pd.to_datetime(T.tx * 3600, unit='s').dt.strftime('%Y-%m')).usd.sum(); eq = T.sort_values('tx').usd.cumsum().values; dd = (np.maximum.accumulate(eq) - eq).max()
        ev = pd.concat([pd.Series(T.mar.values, index=T.t.values), pd.Series(-T.mar.values, index=T.tx.values)]).sort_index(kind='stable').groupby(level=0).sum().cumsum()
        hrs = np.arange(T.t.min(), T.tx.max() + 1); mh = ev.reindex(hrs).ffill().fillna(0).values
        res.append(dict(tot=T.usd.sum(), pm=mon.mean(), pos=(mon > 0).mean() * 100, worst=mon.min(), best=mon.max(), dd=dd, peak=mh.max(), p95=np.quantile(mh, .95), med=np.median(mh), n=len(T), nmon=len(mon),
                        **{p[0]: T[(T.t >= p[1]) & (T.t < p[2])].usd.sum() for p in P}))
    m = {k: float(np.median([x[k] for x in res])) for k in res[0]}
    print('  портфель: %d угод | разом %+.0f $ | на місяць %+.0f $ (місяців %d, плюсових %.0f%%; найгірший %+.0f, найкращий %+.0f) | просадка %.0f $ | застава: пік %.0f, 95%% часу до %.0f, медіана %.0f $' % (
        m['n'], m['tot'], m['pm'], m['nmon'], m['pos'], m['worst'], m['best'], m['dd'], m['peak'], m['p95'], m['med']))
    print('  по роках: ' + ' | '.join('%s: %+.0f $ (%+.0f на місяць)' % (p[0], m[p[0]], m[p[0]] / (12 if i < 2 else 13.2)) for i, p in enumerate(P))); return m


if __name__ == '__main__':
    assert S.CG3
    C = cands(); print('кандидатів:', C.k.value_counts().to_dict())
    report('V0: як зараз наживо (v2 + L1)', C, ['L1', 'v2'])
    report('V1: усі п\'ять, одна монета — одна позиція', C, PRIO)
    report('V2: те саме, але L1 і LF можуть тримати одну монету', C, PRIO, share=('L1', 'LF'))
    for k in ('LF', 'PS', 'CR'):
        report('окремо: v2 + L1 + %s' % k, C, ['L1', 'v2', k])
