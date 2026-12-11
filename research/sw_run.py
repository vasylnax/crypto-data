"""PUB-6 SW (HYPOTHESES.md 12.12.2026): «зняли стопи за рівнем і повернулись» на годинних даних. Спершу hm_build.py.
ST_SUP=cg3 python3 research/sw_run.py"""
import os, sys, pickle, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
from numba import njit
import st_lib as S

COST, SLIP, K, LIFE, MAXH, GAP = .0025, .003, 5, 168, 72, 24


@njit(cache=True)
def sweep(h, l, c, F, side, rr, pool, K, life, maxh, gap, cost, slip):
    n = len(c); LV = np.empty(512); LB = np.empty(512, np.int64); nl = 0; oi = np.empty(n // 8 + 8, np.int64); orr = np.empty(n // 8 + 8); ost = np.empty(n // 8 + 8, np.int8); k = 0
    pos = False; e = 0.0; sp = 0.0; tp = 0.0; ie = 0; last = -10 ** 9
    for i in range(2 * K, n):
        if not (np.isfinite(c[i]) and np.isfinite(h[i]) and np.isfinite(l[i])):
            continue
        if pos:
            px = 0.0; st = 0
            if side < 0:
                if h[i] >= sp:
                    px = sp; st = 1
                elif l[i] <= tp:
                    px = tp
            else:
                if l[i] <= sp:
                    px = sp; st = 1
                elif h[i] >= tp:
                    px = tp
            if px == 0.0 and i - ie >= maxh:
                px = c[i]
            if px > 0:
                orr[k] = side * (px / e - 1) - cost - side * (F[i] - F[ie]) - (slip if st == 1 else 0.0); oi[k] = ie; ost[k] = st; k += 1; pos = False
        j = i - K; x = h[j] if side < 0 else l[j]; sw = np.isfinite(x)
        if sw:
            for q in range(j - K, j + K + 1):
                y = h[q] if side < 0 else l[q]
                if not np.isfinite(y) or ((y > x) if side < 0 else (y < x)):
                    sw = False; break
        if sw:
            for q in range(j + 1, i):
                if (c[q] > x) if side < 0 else (c[q] < x):
                    sw = False; break
        if sw and nl < 512:
            LV[nl] = x; LB[nl] = j; nl += 1
        ns = 0; lo = 1e300; hi = -1e300; m = 0; isp = False
        for q in range(nl):
            lv = LV[q]
            if LB[q] < i - life:
                continue
            if side < 0:
                swept = h[i] > lv * 1.001 and c[i] < lv; broke = c[i] > lv
            else:
                swept = l[i] < lv * .999 and c[i] > lv; broke = c[i] < lv
            if swept:
                ns += 1; lo = min(lo, lv); hi = max(hi, lv)
                continue
            if broke:
                continue
            LV[m] = lv; LB[m] = LB[q]; m += 1
        nl = m
        if ns >= 2 and hi / lo - 1 <= .005:
            isp = True
        if ns >= 1 and (isp or not pool) and (not pos) and i - last >= gap and k < len(oi) - 1:
            e = c[i]
            if side < 0:
                sp = h[i] * 1.002; risk = sp / e - 1; tp = e * (1 - rr * risk)
            else:
                sp = l[i] * .998; risk = 1 - sp / e; tp = e * (1 + rr * risk)
            if risk >= .005 and risk <= .08:
                pos = True; ie = i; last = i
    return oi[:k], orr[:k], ost[:k]


if __name__ == '__main__':
    assert S.CG3
    Z = np.load('/tmp/ws3/hm.npz'); t0 = int(Z['t0']); H, L, C, FR = (Z[k] for k in 'hlcf'); nc, n = C.shape; OUT = {}
    for pool in (False, True):
        for rr in (1.5, 3.0):
            for side in (1, -1):
                T = []
                for i in range(nc):
                    c = C[i].astype(np.float64)
                    if np.isfinite(c).sum() < 500:
                        continue
                    a, r, st = sweep(H[i].astype(np.float64), L[i].astype(np.float64), c, np.cumsum(np.nan_to_num(FR[i]).astype(np.float64)), side, rr, pool, K, LIFE, MAXH, GAP, COST, SLIP)
                    if len(a):
                        T.append(pd.DataFrame(dict(ci=i, t=a + t0, r=r, st=st)))
                D = pd.concat(T, ignore_index=True); OUT[(pool, rr, side)] = D; t = D.t.values; r = D.r.values; tr = t < S.T_L; y0 = t < S.T_Y2; y1 = tr & ~y0; te = ~tr; tm = (S.T_L + t.max()) / 2; v = r[te]; tt = t[te]
                sel = r[tr].mean() >= .003 and S.tweek(r[tr], t[tr]) >= 3 and r[y0].mean() > 0 and r[y1].mean() > 0
                print('%-14s тейк ×%.1f %s | навчання: n %6d, %+5.2f%% (роки %+5.2f / %+5.2f), t %+5.1f %s | останній рік: n %6d, %+5.2f%%, t %+5.1f, половини %+5.2f / %+5.2f | стопів %2.0f%%, плюсових %2.0f%%, до витрат %+5.2f%%' % (
                    'пул рівнів' if pool else 'будь-який рівень', rr, 'ЛОНГ' if side > 0 else 'ШОРТ', tr.sum(), r[tr].mean() * 100, r[y0].mean() * 100, r[y1].mean() * 100, S.tweek(r[tr], t[tr]), 'ВІДБІР' if sel else '      ',
                    te.sum(), v.mean() * 100, S.tweek(v, tt), v[tt < tm].mean() * 100, v[tt >= tm].mean() * 100, D.st.mean() * 100, (r > 0).mean() * 100, (r.mean() + COST + SLIP * D.st.mean()) * 100), flush=True)
    pickle.dump(OUT, open('/tmp/ws3/sw.pkl', 'wb'))
