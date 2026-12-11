"""PUB-2 PT (HYPOTHESES.md 11.12.2026): парна торгівля на годинних даних. Спершу hm_build.py.
ST_SUP=cg3 python3 research/pt_run.py"""
import os, sys, pickle, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
from numba import njit
import st_lib as S

COST, ZSTOP, MAXH, FORM, STEP, NTOP, NPAIR, CMIN = .0025, 4.0, 336, 2160, 720, 40, 20, .75


@njit(cache=True)
def trade(z, pa, pb, FA, FB, a0, a1, z0, zstop, maxh, cost):
    oi = np.empty(64, np.int64); oj = np.empty(64, np.int64); orr = np.empty(64); k = 0; pos = 0; ie = 0; blocked = False
    for i in range(a0, len(z)):
        if not (np.isfinite(z[i]) and np.isfinite(pa[i]) and np.isfinite(pb[i])):
            continue
        if pos == 0:
            if i >= a1:
                break
            if (not blocked) and abs(z[i]) >= z0 and abs(z[i]) < zstop and k < 64:
                pos = 1 if z[i] > 0 else -1; ie = i
        else:
            st = z[i] * pos >= zstop
            if z[i] * pos <= 0 or st or i - ie >= maxh:
                orr[k] = .5 * (-pos * (pa[i] / pa[ie] - 1) + pos * (pb[i] / pb[ie] - 1)) + .5 * pos * ((FA[i] - FA[ie]) - (FB[i] - FB[ie])) - cost; oi[k] = ie; oj[k] = i; k += 1; pos = 0
                if st:
                    blocked = True
    return oi[:k], oj[:k], orr[:k]


if __name__ == '__main__':
    assert S.CG3
    Z = np.load('/tmp/ws3/hm.npz'); t0 = int(Z['t0']); C = Z['c'].astype(np.float64); Q = np.nan_to_num(Z['q']).astype(np.float64); F = np.cumsum(np.nan_to_num(Z['f']).astype(np.float64), 1); LC = np.log(C); nc, n = C.shape
    VAR = [(W, z0) for W in (720, 336) for z0 in (2.0, 2.5)]; T = {v: [] for v in VAR}; busy = {}; npairs = []
    for f in range(FORM, n - STEP, STEP):
        ok = (np.isfinite(C[:, f - FORM:f]).sum(1) >= FORM - 60) & np.isfinite(C[:, f - 1]); vol = np.where(ok, Q[:, f - FORM:f].sum(1), -1); top = np.argsort(-vol)[:NTOP]; top = top[vol[top] > 0]
        R = np.nan_to_num(np.diff(LC[top, f - FORM:f], axis=1)); cc = np.corrcoef(R); P = [(cc[a, b], top[a], top[b]) for a in range(len(top)) for b in range(a + 1, len(top)) if cc[a, b] >= CMIN]; P.sort(reverse=True); P = P[:NPAIR]; npairs.append(len(P))
        for _, a, b in P:
            for W, z0 in VAR:
                s0 = f - W; e = min(n, f + STEP + MAXH + 1); s = pd.Series(LC[a, s0:e] - LC[b, s0:e]); z = ((s - s.rolling(W, min_periods=W - 24).mean()) / s.rolling(W, min_periods=W - 24).std()).values
                a0 = max(W, busy.get((a, b, W, z0), -1) - s0 + 1); i, j, r = trade(z, C[a, s0:e], C[b, s0:e], F[a, s0:e], F[b, s0:e], a0, W + STEP, z0, ZSTOP, MAXH, COST)
                if len(i):
                    busy[(a, b, W, z0)] = s0 + int(j[-1]); T[(W, z0)].append(pd.DataFrame(dict(a=a, b=b, t=i + s0 + t0, tx=j + s0 + t0, r=r)))
    print('формувань %d, пар у середньому %.1f' % (len(npairs), np.mean(npairs)))
    for (W, z0), L in T.items():
        D = pd.concat(L, ignore_index=True); t = D.t.values; r = D.r.values; tr = t < S.T_L; y0 = t < S.T_Y2; y1 = tr & ~y0; te = ~tr; tm = (S.T_L + t.max()) / 2; v = r[te]; tt = t[te]
        sel = r[tr].mean() >= .005 and S.tweek(r[tr], t[tr]) >= 3 and r[y0].mean() > 0 and r[y1].mean() > 0
        print('вікно %2d діб, вхід |z| >= %.1f | навчання: n %4d, %+5.2f%% (роки %+5.2f / %+5.2f), t %+4.1f %s | останній рік: n %4d, %+5.2f%%, t %+4.1f, половини %+5.2f / %+5.2f, плюсових %2.0f%% | тримання %.1f діб, до витрат %+5.2f%% / %+5.2f%%' % (
            W // 24, z0, tr.sum(), r[tr].mean() * 100, r[y0].mean() * 100, r[y1].mean() * 100, S.tweek(r[tr], t[tr]), 'ВІДБІР' if sel else '      ', te.sum(), v.mean() * 100, S.tweek(v, tt), v[tt < tm].mean() * 100, v[tt >= tm].mean() * 100,
            (v > 0).mean() * 100, (D.tx - D.t).mean() / 24, (r[tr].mean() + COST) * 100, (v.mean() + COST) * 100))
    pickle.dump(T, open('/tmp/ws3/pt.pkl', 'wb'))
