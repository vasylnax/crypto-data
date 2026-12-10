"""SX2 (HYPOTHESES.md 10.12.2026): ширша сітка шорту SA — поріг падіння OI, вікно OI, памп, відкат, 100 виходів."""
import glob, math, os, sys, pickle, time; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
from numba import njit
import bth_lib as L
from search_run import DIRS, T_Y2, T_L, SKIP, COST, SLIP
from tt_run import TRADFI
from oml_run import tweek

KS = (1.5, 2.0, 3.0)
DS = ((0.05, 0.20), (0.10, 0.35), (0.20, 0.50))
FS = (0.8, 0.7, 0.6, 0.5, 0.4, 0.3)
WS = (72, 168, 336)
SIGS = [(k, d, f, w) for k in KS for d in DS for f in FS for w in WS]
STOPS = np.array([0.10, 0.15, 0.20, 0.30, 0.45]); TPS = np.array([0.10, 0.20, 0.30, 0.50, 0.70]); HOLDS = np.array([72, 168, 336, 720])
EX = [(s, t, h) for s in STOPS for t in TPS for h in HOLDS]
NE = len(EX)


def sname(sg):
    k, d, f, w = sg
    return 'памп >=%.1fx, відкат %d–%d%%, OI <=%d%% макс. %dд' % (k, d[0] * 100, d[1] * 100, f * 100, w // 24)


def ename(j):
    s, t, h = EX[j]
    return 'стоп %d / тейк %d / %d дн' % (s * 100, t * 100, h // 24)


@njit
def outs(h, l, c, P, i, stops, tps, holds, cost, slip, out):
    e = c[i]; N = len(c); Hm = 0
    for x in holds:
        Hm = max(Hm, x)
    ns, nt, nh = len(stops), len(tps), len(holds)
    BIG = 1 << 40
    js = np.full(ns, BIG, np.int64); jt = np.full(nt, BIG, np.int64)
    if not (e > 0):
        out[:] = np.nan; return
    for j in range(i + 1, min(i + Hm + 1, N)):
        if not (h[j] > 0) or not (l[j] > 0):
            continue
        for k in range(ns):
            if js[k] == BIG and h[j] >= e * (1 + stops[k]):
                js[k] = j
        for m in range(nt):
            if jt[m] == BIG and l[j] <= e * (1 - tps[m]):
                jt[m] = j
    n = 0
    for k in range(ns):
        for m in range(nt):
            for hh in range(nh):
                H = holds[hh]; st = stops[k]
                if i + H + 1 >= N:
                    out[n] = np.nan; n += 1; continue
                if js[k] <= i + H and js[k] <= jt[m]:
                    pn = -st - slip; je = js[k]; tm = False
                elif jt[m] <= i + H:
                    pn = tps[m]; je = jt[m]; tm = False
                else:
                    je = i + H; tm = True; q = je
                    while q > i and not (c[q] > 0):
                        q -= 1
                    if q == i:
                        out[n] = np.nan; n += 1; continue
                    pn = 1 - c[q] / e
                end = min(je + (2 if tm else 1), N)
                fs = P[end] - P[i + 2] if end > i + 2 else 0.0
                out[n] = max(pn - cost + fs, -st - slip); n += 1


@njit
def pick(m, cool):
    res = np.empty(len(m), np.int64); n = 0; free = -1
    for i in range(len(m)):
        if m[i] and i >= free:
            res[n] = i; n += 1; free = i + cool
    return res[:n]


def main():
    t0 = time.time(); C = []  # (s, yi, t0, h, l, c, P, ok)
    masks = []
    for d, yi in DIRS:
        for fn in sorted(glob.glob(d + '/*.npz')):
            s = os.path.basename(fn)[:-4]
            if s in SKIP or s in TRADFI:
                continue
            try:
                df = L.load(fn)
            except Exception:  # noqa: BLE001
                continue
            ix = pd.RangeIndex(int(df.index.min()), int(df.index.max()) + 1); df = df.reindex(ix); df['fr'] = df.fr.fillna(0.0)
            if df.c.notna().sum() < 24 * 30:
                continue
            lo, hi = {0: (0, T_Y2), 1: (T_Y2, T_L), 2: (T_L, 10 ** 9)}[yi]
            t = df.index.values; c = df.c; oi = df.oi; qv = df.qv.rolling(24).sum().values
            ok = (t >= lo) & (t < hi) & (qv >= 3e6) & np.isfinite(c.values) & (t <= t.max() - 722)
            lo90 = (c / df.l.rolling(2160, min_periods=1500).min()).values
            hi7 = (c / df.h.rolling(168, min_periods=120).max() - 1).values
            oir = {w: (oi / oi.rolling(w, min_periods=int(w * 0.7)).max()).values for w in WS}
            h, l, cv, fr = (df[k].values.astype(np.float64) for k in ('h', 'l', 'c', 'fr'))
            P = np.concatenate([[0.0], np.cumsum(fr)])
            ci = len(C); C.append((s, yi, int(t[0]), h, l, cv, P, ok))
            mk = {}
            for k in KS:
                a = ok & (lo90 >= k)
                for dd in DS:
                    b = a & (hi7 <= -dd[0]) & (hi7 >= -dd[1])
                    if not b.any():
                        continue
                    for w in WS:
                        for f in FS:
                            m = b & (np.nan_to_num(oir[w], nan=9) <= f)
                            if m.any():
                                mk[(k, dd, f, w)] = pick(m, 168)
            masks.append(mk)
    print('монет-років %d, %.0f с' % (len(C), time.time() - t0), flush=True)
    # унікальні події
    key = {}; rows = []
    for ci, mk in enumerate(masks):
        for sg, idx in mk.items():
            for i in idx:
                kk = (ci, int(i))
                if kk not in key:
                    key[kk] = len(rows); rows.append(kk)
    V = np.full((len(rows), NE), np.nan); tmp = np.empty(NE)
    for r, (ci, i) in enumerate(rows):
        s, yi, ts, h, l, cv, P, ok = C[ci]
        outs(h, l, cv, P, i, STOPS, TPS, HOLDS, COST, SLIP, tmp); V[r] = tmp
    R_ci = np.array([a for a, _ in rows]); R_i = np.array([b for _, b in rows])
    R_yi = np.array([C[a][1] for a in R_ci]); R_t = np.array([C[a][2] + b for a, b in rows])
    print('унікальних подій %d, %.0f с' % (len(rows), time.time() - t0), flush=True)
    EV = {}
    for sg in SIGS:
        rr = [key[(ci, int(i))] for ci, mk in enumerate(masks) if sg in mk for i in mk[sg]]
        EV[sg] = np.array(rr, np.int64)
    # навчання
    tr_res = {}
    for sg in SIGS:
        rr = EV[sg]; tr = rr[R_yi[rr] < 2]
        best = None
        if len(tr) >= 30:
            for j in range(NE):
                v = V[tr, j]; g = np.isfinite(v)
                if g.sum() < 30:
                    continue
                y0 = np.nanmean(V[tr[R_yi[tr] == 0], j]); y1 = np.nanmean(V[tr[R_yi[tr] == 1], j])
                if not (y0 > 0 and y1 > 0):
                    continue
                tw = tweek(v[g], R_t[tr][g])
                if tw == tw and (best is None or tw > best[0]):
                    best = (tw, j, np.nanmean(v), y0, y1)
        tr_res[sg] = best
    # «шорт будь-чого» в ту саму годину з тим самим виходом
    byyear = {}
    for ci, (s, yi, ts, h, l, cv, P, ok) in enumerate(C):
        byyear.setdefault(yi, []).append(ci)
    bcache = {}; one = np.empty(1)

    def base(yi, tabs, j):
        kk = (yi, tabs, j)
        if kk in bcache:
            return bcache[kk]
        st, tp, hd = EX[j]; vals = []
        for ci in byyear[yi]:
            s, _, ts, h, l, cv, P, ok = C[ci]; i = tabs - ts
            if 0 <= i < len(cv) and ok[i]:
                outs(h, l, cv, P, i, np.array([st]), np.array([tp]), np.array([hd]), COST, SLIP, one)
                if one[0] == one[0]:
                    vals.append(one[0])
        bcache[kk] = np.mean(vals) if vals else np.nan
        return bcache[kk]

    def stats(rr, j, yi_sel, exc=True):
        r = rr[np.isin(R_yi[rr], yi_sel)]; v = V[r, j]; g = np.isfinite(v); r = r[g]; v = v[g]; tt = R_t[r]
        if len(v) < 3:
            return dict(n=len(v))
        mid = np.median(tt); o = dict(n=len(v), m=v.mean() * 100, win=(v > 0).mean() * 100, t=tweek(v, tt),
                                      h1=v[tt < mid].mean() * 100, h2=v[tt >= mid].mean() * 100)
        if exc:
            b = np.array([base(R_yi[x], R_t[x], j) for x in r]); o['ex'] = np.nanmean(v - b) * 100; o['base'] = np.nanmean(b) * 100
        return o

    ranked = sorted([(b[0], sg) for sg, b in tr_res.items() if b], key=lambda x: -x[0])
    print('\nподій з виходом, де обидва роки навчання в плюсі: %d зі %d; з t >= 3: %d' % (len(ranked), len(SIGS), sum(1 for x in ranked if x[0] >= 3)))
    fin = [sg for tw, sg in ranked if tw >= 3][:5]
    out = {'tr_res': tr_res, 'fin': fin, 'rows': []}
    print('\nФІНАЛІСТИ (відбір на навчанні), перевірка на останньому році:')
    for sg in fin:
        tw, j, m, y0, y1 = tr_res[sg]
        a0 = stats(EV[sg], j, [0]); a1 = stats(EV[sg], j, [1]); te = stats(EV[sg], j, [2])
        okk = te['n'] >= 30 and te['m'] >= 2 and te['t'] >= 2 and te['h1'] > 0 and te['h2'] > 0 and te['ex'] > 0
        print('  %s | %s\n    навчання %+.2f%% (роки %+.2f / %+.2f), t %.1f, надлишок по роках %+.2f / %+.2f в.п.\n'
              '    ост. рік: угод %d, %+.2f%%, плюсових %.0f%%, t %.1f, половини %+.2f / %+.2f, шорт будь-чого %+.2f, надлишок %+.2f → %s'
              % (sname(sg), ename(j), m * 100, y0 * 100, y1 * 100, tw, a0['ex'], a1['ex'], te['n'], te['m'], te['win'], te['t'], te['h1'], te['h2'], te['base'], te['ex'],
                 'ЗАРАХОВАНО' if okk else 'не зараховано'), flush=True)
        out['rows'].append(('fin', sg, j, a0, a1, te, okk))
    print('\nОПИСОВО: памп >=2x, відкат 10–35%, вікно OI 7 днів:')
    j0 = EX.index((0.30, 0.30, 720))
    for f in FS:
        sg = (2.0, (0.10, 0.35), f, 168); rr = EV[sg]
        a = stats(rr, j0, [0, 1], exc=False); a0 = stats(rr, j0, [0], exc=False); a1 = stats(rr, j0, [1], exc=False); te = stats(rr, j0, [2])
        b = tr_res[sg]
        line = '  OI <=%d%%: [стоп 30/тейк 30/30 дн] навч. %d угод %+.2f%% (%+.2f / %+.2f) | ост. рік %d угод %+.2f%%, t %.1f, половини %+.2f / %+.2f, надлишок %+.2f' % (
            f * 100, a['n'], a['m'], a0['m'], a1['m'], te['n'], te['m'], te['t'], te['h1'], te['h2'], te['ex'])
        if b:
            tb = stats(rr, b[1], [2])
            line += '\n           [найкращий навч.: %s] навч. %+.2f%% t %.1f | ост. рік %+.2f%%, t %.1f, половини %+.2f / %+.2f, надлишок %+.2f' % (
                ename(b[1]), b[2] * 100, b[0], tb['m'], tb['t'], tb['h1'], tb['h2'], tb['ex'])
        print(line, flush=True); out['rows'].append(('f', sg, j0, a, te, b))
    # скільки подій «працюють» на останньому році з виходом, обраним на навчанні
    n2 = 0; nex = 0; nn = 0
    for sg, b in tr_res.items():
        if not b:
            continue
        te = stats(EV[sg], b[1], [2], exc=False)
        if te['n'] >= 30:
            nn += 1; n2 += te['t'] >= 2
    print('\nз %d подій (з виходом, обраним на навчанні, >= 30 угод на ост. році): t >= 2 на останньому році — %d' % (nn, n2))
    # теплова карта виходів для SA2
    sg = (2.0, (0.10, 0.35), 0.5, 168); rr = EV[sg]
    print('\nSA2: виходи (навчання / ост. рік, %% на угоду):')
    for hd in HOLDS:
        print('  тримання %d дн:' % (hd // 24))
        for st in STOPS:
            cells = []
            for tp in TPS:
                j = EX.index((st, tp, hd)); a = stats(rr, j, [0, 1], exc=False); te = stats(rr, j, [2], exc=False)
                cells.append('т%d %+5.1f/%+5.1f' % (tp * 100, a['m'], te['m']))
            print('    стоп %2d: %s' % (st * 100, ' | '.join(cells)))
    print('\nSA2, тримання 30 дн: надлишок над «шорт будь-чого» по роках (2023-24 / 2024-25 / ост. рік), в.п.:')
    for st in STOPS:
        cells = []
        for tp in TPS:
            j = EX.index((st, tp, 720)); e = [stats(rr, j, [y])['ex'] for y in (0, 1, 2)]
            cells.append('т%d %+.1f/%+.1f/%+.1f' % (tp * 100, *e))
        print('    стоп %2d: %s' % (st * 100, ' | '.join(cells)), flush=True)
    pickle.dump(out, open('/tmp/sx2.pkl', 'wb'))
    print('готово %.0f с' % (time.time() - t0))


if __name__ == '__main__':
    main()
