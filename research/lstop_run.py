"""LSTOP (HYPOTHESES.md 12.12.2026): стоп L1 нижче оціненої зони ліквідацій лонгів, окремо для кожної угоди; розмір — сталий або з однаковим ризиком.
ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/lstop_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np
import st_lib as S, l1a_run as A

HOLD, BASE, BST, LEVS, BUF = 720, 750.0, .34, (3, 5, 10, 20), .03


def depths(h, l, c, oi, i):
    """Глибини (частка від поточної ціни) і маси оцінених ліквідацій лонгів нижче ціни."""
    e = c[i]; a = max(1, i - 720); ml = np.minimum.accumulate(l[a + 1:i + 1][::-1])[::-1]          # ml[k] = мінімум l[a+1+k .. i]
    d = oi[a:i] - oi[a - 1:i - 1]; px = c[a:i]; ok = np.isfinite(d) & (d > 0) & np.isfinite(px) & (px > 0); D = []; M = []
    for lv in LEVS:
        lev = px * (1 - .9 / lv); m = ok & (ml > lev) & (lev < e) & (lev >= e * .4); D.append(1 - lev[m] / e); M.append(d[m] * px[m])
    D = np.concatenate(D); M = np.concatenate(M); o = np.argsort(D); return D[o], M[o]


def qdepth(D, M, q):
    if not len(D) or M.sum() <= 0:
        return np.nan
    cs = np.cumsum(M) / M.sum(); return float(D[np.searchsorted(cs, q)]) if q < 1 else float(D[-1])


def sim(h, l, c, P, i, st, usd):
    n = len(c); e = c[i]; end = min(i + HOLD, n - 1); why = 'час'; j = end; px = c[end]
    for q in range(i + 1, end + 1):
        if not (l[q] > 0):
            continue
        if l[q] <= e * (1 - st):
            why = 'стоп'; j = q; px = e * (1 - st); break
        if h[q] >= e * 2:
            why = 'тейк'; j = q; px = e * 2; break
    return usd * (px / e - 1) - S.COST * usd - usd * (P[j] - P[i]) - (S.SLIP * usd if why == 'стоп' else 0), j, why


if __name__ == '__main__':
    assert S.CG3
    H = A.load(); E = A.ev_bot(H, A.mask(H, om=.4)); names = S.all_names(); VAR = ['база 34%', 'A80', 'A90', 'B7', 'B3']; R = {(v, z): [] for v in VAR for z in (0, 1)}; Q = []
    for ci, g in E.groupby('ci'):
        df = S.load_st(names[ci]); df = df.loc[:df.c.last_valid_index()]; h, l, c, oi = (df[x].values.astype(float) for x in ('h', 'l', 'c', 'oi')); P = np.cumsum(np.nan_to_num(df.fr.values)); t0 = int(df.index[0]); n = len(c)
        for t in g.t.values:
            i = int(t) - t0
            if i + 3 >= n or i < 200 or not (c[i] > 0):
                continue
            D, M = depths(h, l, c, oi, i); q5, q8, q9 = (qdepth(D, M, q) for q in (.5, .8, .9)); Q.append((q5, q8, q9)); e = c[i]
            st = {'база 34%': BST, 'A80': q8 + BUF, 'A90': q9 + BUF, 'B7': 1 - np.nanmin(l[max(0, i - 167):i + 1]) / e + BUF, 'B3': 1 - np.nanmin(l[max(0, i - 71):i + 1]) / e + BUF}
            for v in VAR:
                s = float(np.clip(st[v], .20, .50)) if np.isfinite(st[v]) else BST
                for z in (0, 1):
                    usd = BASE if z == 0 else float(np.clip(BASE * BST / s, 375, 1500)); x = sim(h, l, c, P, i, s, usd); R[(v, z)].append((int(t), ci, x[0], t0 + x[1], x[2], s, usd))
    Q = np.array(Q); print('сигналів %d; за оцінкою карти маса ліквідацій лонгів вичерпується: половина — до −%.0f%%, 80%% — до −%.0f%%, 90%% — до −%.0f%% (медіани); без карти %.0f%%' % (
        len(Q), np.nanmedian(Q[:, 0]) * 100, np.nanmedian(Q[:, 1]) * 100, np.nanmedian(Q[:, 2]) * 100, np.isnan(Q[:, 1]).mean() * 100))
    split = int(np.median([x[0] for x in R[('база 34%', 0)]])); ref = None
    for z in (0, 1):
        for v in VAR:
            if z == 1 and v == 'база 34%':
                continue
            op = []; tk = []
            for t, ci, pnl, e, why, s, usd in sorted(R[(v, z)]):
                op = [(ee, cc) for ee, cc in op if ee > t]
                if len(op) >= 8 or any(cc == ci for ee, cc in op):
                    continue
                op.append((e, ci)); tk.append((t, pnl, e, why, s, usd))
            a = np.array([(x[0], x[1], x[2], x[4], x[5]) for x in tk], float); h2 = a[:, 0] >= split; o = np.argsort(a[:, 2]); eq = np.cumsum(a[o, 1]); dd = (np.maximum.accumulate(np.r_[0, eq]) - np.r_[0, eq]).max(); u = (a[~h2, 1].sum(), a[h2, 1].sum())
            if ref is None:
                ref = (u, dd); mark = '  (база)'
            else:
                mark = '  ← КРАЩЕ' if u[0] > ref[0][0] and u[1] > ref[0][1] and dd <= 1.25 * ref[1] else ''
            print('%-9s %-15s | угод %3d | $ %+6.0f / %+6.0f | просадка $%5.0f | стопів %2.0f%%, тейків %2.0f%% | глибина стопа: медіана %2.0f%%, на межі 20%% — %2.0f%%, на межі 50%% — %2.0f%% | сума: медіана $%4.0f | найгірша $%+4.0f%s' % (
                v, 'сума $750' if z == 0 else 'однаковий ризик', len(tk), u[0], u[1], dd, np.mean([x[3] == 'стоп' for x in tk]) * 100, np.mean([x[3] == 'тейк' for x in tk]) * 100, np.median(a[:, 3]) * 100, (a[:, 3] <= .2001).mean() * 100,
                (a[:, 3] >= .4999).mean() * 100, np.median(a[:, 4]), a[:, 1].min(), mark))
