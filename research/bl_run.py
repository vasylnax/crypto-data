"""PUB-3 BL (HYPOTHESES.md 11.12.2026): альти запізнюються за біткоїном на п'ятихвилинках. Дані /tmp/k5/k5_*.npz (альти) і k5x_99.npz (BTC).
python3 research/bl_run.py"""
import glob
import numpy as np

COST, THR, GAP = .0025, .006, 6

if __name__ == '__main__':
    R = {}
    for f in sorted(glob.glob('/tmp/k5/k5_*.npz')) + ['/tmp/k5/k5x_99.npz']:
        z = np.load(f)
        for k in z.files:
            if k.endswith('__c'):
                s = k[:-3]; R[s] = (int(z[s + '__t0']), z[k], z[s + '__q'])
    b0, bc, _ = R.pop('BTCUSDT'); R.pop('ETHUSDT', None); names = sorted(R); T = len(bc); A = np.full((len(names), T), np.nan, np.float32); V = np.zeros((len(names), T), np.float32)
    for i, s in enumerate(names):
        a0, c, q = R[s]; lo = max(a0, b0); hi = min(a0 + len(c), b0 + T)
        if hi > lo:
            A[i, lo - b0:hi - b0] = c[lo - a0:hi - a0]; V[i, lo - b0:hi - b0] = q[lo - a0:hi - a0]
    r5 = np.full(T, np.nan); r5[1:] = bc[1:] / bc[:-1] - 1; ev = []; last = -99
    for t in np.flatnonzero(np.abs(r5) >= THR):
        if t - last >= GAP and 2016 <= t < T - 13:
            ev.append(t); last = t
    ev = np.array(ev); cut = ev[int(len(ev) * 2 / 3)]; cs = np.cumsum(V.astype(np.float64), 1)
    print('монет %d, пʼятихвилинок %d (%.0f діб), подій %d (вгору %d, вниз %d); навчання до події №%d' % (len(names), T, T / 288, len(ev), (r5[ev] > 0).sum(), (r5[ev] < 0).sum(), int(len(ev) * 2 / 3)))
    HZ = (1, 3, 6, 12); G = ('усі альти', 'ще не рушили', 'менш ліквідні'); res = {(g, k, d): [] for g in G for k in HZ for d in (1, -1)}
    for t in ev:
        d = 1 if r5[t] > 0 else -1; a5 = A[:, t] / A[:, t - 1] - 1; ok = np.isfinite(a5) & np.isfinite(A[:, t + 12]); v7 = cs[:, t] - cs[:, t - 2016]; medv = np.median(v7[ok]) if ok.any() else 0
        M = {'усі альти': ok, 'ще не рушили': ok & (d * a5 < .25 * abs(r5[t])), 'менш ліквідні': ok & (v7 < medv)}
        for k in HZ:
            x = d * (A[:, t + k] / A[:, t] - 1)
            for g in G:
                m = M[g] & np.isfinite(x)
                if m.sum() >= 10:
                    res[(g, k, d)].append((t, float(x[m].mean())))
    for d in (1, -1):
        print('\nBTC %s >= 0.6%% за 5 хв → %s альтів' % ('ВГОРУ' if d > 0 else 'ВНИЗ', 'лонг' if d > 0 else 'шорт'))
        for g in G:
            for k in HZ:
                a = np.array(res[(g, k, d)]); tr = a[:, 0] < cut; x = a[:, 1]; st = lambda v: (v.mean() * 100, v.mean() / (v.std(ddof=1) / np.sqrt(len(v))) if len(v) > 2 else 0.0)
                g1, _ = st(x[tr]); n1, t1 = st(x[tr] - COST); g2, _ = st(x[~tr]); n2, t2 = st(x[~tr] - COST); sel = n1 >= .10 and t1 >= 3
                print('  %-14s вихід через %2d хв | навчання: подій %3d, до витрат %+5.2f%%, після %+5.2f%% (t %+5.1f) %s | перевірка: подій %3d, до витрат %+5.2f%%, після %+5.2f%% (t %+5.1f)%s' % (
                    g, k * 5, tr.sum(), g1, n1, t1, 'ВІДБІР' if sel else '      ', (~tr).sum(), g2, n2, t2, ('  ЗАРАХОВАНО' if (n2 > 0 and t2 >= 2) else '  ні') if sel else ''))
