"""PUB-1 TF (HYPOTHESES.md 11.12.2026): тренд за каналом Дончіана на годинних даних. Спершу hm_build.py.
ST_SUP=cg3 python3 research/tf_run.py"""
import os, sys, pickle, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
from numba import njit
import st_lib as S

COST, SLIP, STOP, MAXH = .0025, .003, .30, 2160


@njit(cache=True)
def run(h, l, c, F, ent, ext, side, stop, maxh, cost, slip):
    n = len(c); oi = np.empty(n, np.int64); oj = np.empty(n, np.int64); orr = np.empty(n); ost = np.empty(n, np.int8); k = 0; pos = False; e = 0.0; ie = 0
    for i in range(n):
        if not np.isfinite(c[i]):
            continue
        if not pos:
            if np.isfinite(ent[i]) and ((c[i] > ent[i]) if side > 0 else (c[i] < ent[i])):
                pos = True; e = c[i]; ie = i
        else:
            px = 0.0; st = 0
            if side > 0 and l[i] <= e * (1 - stop):
                px = e * (1 - stop); st = 1
            elif side < 0 and h[i] >= e * (1 + stop):
                px = e * (1 + stop); st = 1
            elif np.isfinite(ext[i]) and ((c[i] < ext[i]) if side > 0 else (c[i] > ext[i])):
                px = c[i]
            elif i - ie >= maxh:
                px = c[i]
            if px > 0:
                orr[k] = side * (px / e - 1) - cost - side * (F[i] - F[ie]) - (slip if st == 1 else 0.0); oi[k] = ie; oj[k] = i; ost[k] = st; k += 1; pos = False
    return oi[:k], oj[:k], orr[:k], ost[:k]


def stat(t, r):
    tr = t < S.T_L; y0 = t < S.T_Y2; y1 = tr & ~y0; te = ~tr; o = dict(n=int(tr.sum()), m0=r[y0].mean() if y0.any() else np.nan, m1=r[y1].mean() if y1.any() else np.nan, m=r[tr].mean() if tr.any() else np.nan,
                                                                     t=S.tweek(r[tr], t[tr]) if tr.sum() > 5 else 0.0)
    o['sel'] = bool(o['m'] >= .01 and o['t'] >= 3 and o['m0'] > 0 and o['m1'] > 0); v = r[te]; tt = t[te]; o['nT'] = int(te.sum())
    if te.sum() > 5:
        tm = (S.T_L + t.max()) / 2; o.update(mT=v.mean(), tT=S.tweek(v, tt), h1=v[tt < tm].mean() if (tt < tm).any() else np.nan, h2=v[tt >= tm].mean() if (tt >= tm).any() else np.nan, w5=np.sort(v)[:-5].mean(), win=(v > 0).mean())
        o['ok'] = bool(o['nT'] >= 40 and o['mT'] >= .01 and o['tT'] >= 2 and o['h1'] > 0 and o['h2'] > 0 and o['w5'] > 0)
    else:
        o.update(mT=np.nan, tT=0.0, h1=np.nan, h2=np.nan, w5=np.nan, win=np.nan, ok=False)
    return o


if __name__ == '__main__':
    assert S.CG3
    Z = np.load('/tmp/ws3/hm.npz'); t0 = int(Z['t0']); H, L, C, Q, FR = (Z[k] for k in 'hlcqf'); nc, n = C.shape
    cs = np.cumsum(np.nan_to_num(Q).astype(np.float64), 1); V = cs[:, 720::24] - cs[:, :-720:24]; V[~np.isfinite(C[:, 720::24])] = -1; rk = (-V).argsort(0).argsort(0)      # місце за обігом 30 діб, раз на добу
    OUT = {}
    for N in (10, 20, 55, 90):
        for side in (1, -1):
            T = []
            for i in range(nc):
                c = C[i].astype(np.float64); ok = np.isfinite(c)
                if ok.sum() < N * 24 + 200:
                    continue
                h = pd.Series(H[i].astype(np.float64)); l = pd.Series(L[i].astype(np.float64)); F = np.cumsum(np.nan_to_num(FR[i]).astype(np.float64))
                if side > 0:
                    ent = h.rolling(N * 24, min_periods=N * 24).max().shift(1).values; ext = l.rolling(N * 12, min_periods=N * 12).min().shift(1).values
                else:
                    ent = l.rolling(N * 24, min_periods=N * 24).min().shift(1).values; ext = h.rolling(N * 12, min_periods=N * 12).max().shift(1).values
                a, b, r, st = run(h.values, l.values, c, F, ent, ext, side, STOP, MAXH, COST, SLIP)
                if len(a):
                    d = np.clip((a - 720) // 24, 0, rk.shape[1] - 1); T.append(pd.DataFrame(dict(ci=i, t=a + t0, tx=b + t0, r=r, st=st, top=(rk[i, d] < 30) & (a >= 720))))
            T = pd.concat(T, ignore_index=True); OUT[(N, side)] = T
            for lab, D in (('30 найліквідніших', T[T.top]), ('усі монети', T)):
                o = stat(D.t.values, D.r.values); hold = (D.tx - D.t).mean() / 24
                print('N=%2d %s | %-17s | навчання: n %5d, %+6.2f%% (роки %+6.2f / %+6.2f), t %+5.1f %s | останній рік: n %4d, %+6.2f%%, t %+5.1f, половини %+6.2f / %+6.2f, без 5 найкращих %+6.2f%%, плюсових %2.0f%%, стопів %2.0f%%, тримання %4.1f діб %s' % (
                    N, 'ЛОНГ' if side > 0 else 'ШОРТ', lab, o['n'], o['m'] * 100, o['m0'] * 100, o['m1'] * 100, o['t'], 'ВІДБІР' if o['sel'] else '      ', o['nT'], o['mT'] * 100, o['tT'], o['h1'] * 100, o['h2'] * 100, o['w5'] * 100,
                    o['win'] * 100, D.st.mean() * 100, hold, ('ЗАРАХОВАНО' if o['ok'] else 'ні') if o['sel'] else ''), flush=True)
    pickle.dump(OUT, open('/tmp/ws3/tf.pkl', 'wb'))
