"""L1G (HYPOTHESES.md 11.12.2026): L1 з двома усередненнями, малим тейком, без стопа. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/l1g_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np
from numba import njit
import st_lib as S, l1a_run as A

SZ = np.array([500., 500., 1000.]); COST, SLIP = S.COST, S.SLIP


@njit(cache=True)
def grid(h, l, c, P, i, d, X, hold, stop, sz, cost, slip):
    """Повертає (прибуток $, індекс виходу, докупівель, найбільший паперовий мінус $, причина: 0 час, 1 тейк, 2 стоп)."""
    n = len(c); e = c[i]; end = min(i + hold, n - 1); qty = np.zeros(3); fp = np.zeros(3); ft = np.zeros(3, np.int64); nf = 1; qty[0] = sz[0] / e; fp[0] = e; ft[0] = i; worst = 0.0; why = 0; px = c[end]; j = end
    for q in range(i + 1, end + 1):
        lo = l[q]; hi = h[q]; filled = False
        if not (lo > 0):
            continue
        while nf < 3 and lo <= e * (1 - d * nf):
            lv = e * (1 - d * nf); qty[nf] = sz[nf] / lv; fp[nf] = lv; ft[nf] = q; nf += 1; filled = True
        u = 0.0
        for k in range(nf):
            u += qty[k] * (lo - fp[k])
        if u < worst:
            worst = u
        if stop > 0 and lo <= e * (1 - stop):
            why = 2; px = e * (1 - stop); j = q; break
        tq = 0.0; tc = 0.0
        for k in range(nf):
            tq += qty[k]; tc += qty[k] * fp[k]
        avg = tc / tq
        if not filled and hi >= avg * (1 + X):
            why = 1; px = avg * (1 + X); j = q; break
    pnl = 0.0
    for k in range(nf):
        notional = qty[k] * fp[k]; pnl += qty[k] * (px - fp[k]) - cost * notional - notional * (P[j] - P[ft[k]])
        if why == 2:
            pnl -= slip * notional
    return pnl, j, nf - 1, worst, why


@njit(cache=True)
def single(h, l, c, P, i, st, tp, hold, usd, cost, slip):
    n = len(c); e = c[i]; end = min(i + hold, n - 1)
    for q in range(i + 1, end + 1):
        if l[q] > 0 and l[q] <= e * (1 - st):
            return usd * (-st - slip - cost - (P[q] - P[i])), q, 2
        if h[q] >= e * (1 + tp):
            return usd * (tp - cost - (P[q] - P[i])), q, 1
    return usd * (c[end] / e - 1 - cost - (P[end] - P[i])), end, 0


def slots(rows, n=8):
    """rows: (t, ci, pnl, t_exit) → прийняті угоди з урахуванням місць."""
    op = []; out = []
    for t, ci, pnl, te, *rest in sorted(rows):
        op = [(e, c) for e, c in op if e > t]
        if len(op) >= n or any(c == ci for e, c in op):
            continue
        op.append((te, ci)); out.append((t, ci, pnl, te) + tuple(rest))
    return out


def stats(tk):
    a = np.array([(x[0], x[2], x[3]) for x in tk]); te = a[:, 0] >= S.T_L; o = np.argsort(a[:, 2]); eq = np.cumsum(a[o, 1]); dd = (np.maximum.accumulate(np.r_[0, eq]) - np.r_[0, eq]).max()
    return a[~te, 1].sum(), a[te, 1].sum(), dd, a[:, 1].min(), (~te).sum(), te.sum(), (a[:, 2] - a[:, 0]).mean() / 24, (a[:, 1] > 0).mean()


if __name__ == '__main__':
    assert S.CG3
    H = A.load(); E = A.ev_bot(H, A.mask(H, om=0.4)); names = S.all_names(); VAR = [(d, X, hold, stop) for hold in (720, 2160) for stop in (0., .8) for d in (.2, .3, .4) for X in (.2, .3, .4, .6)]
    R = {v: [] for v in VAR}; RA = []; first = []
    for ci, g in E.groupby('ci'):
        df = S.load_st(names[ci]); df = df.loc[:df.c.last_valid_index()]; h, l, c = (np.ascontiguousarray(df[x].values.astype(np.float64)) for x in ('h', 'l', 'c')); P = np.cumsum(np.nan_to_num(df.fr.values.astype(np.float64))); t0 = int(df.index[0]); n = len(c)
        for t in g.t.values:
            i = int(t) - t0
            if i + 3 >= n or not (c[i] > 0):
                continue
            pnl, j, w = single(h, l, c, P, i, .30, 1.0, 720, 2000., COST, SLIP); RA.append((int(t), ci, pnl, t0 + j, w))
            e = c[i]; dn = up = None
            for q in range(i + 1, min(i + 2160, n - 1) + 1):
                if dn is None and l[q] > 0 and l[q] <= e * .7:
                    dn = q
                if up is None and h[q] >= e * 1.4:
                    up = q
                if dn is not None and up is not None:
                    break
            first.append((dn if dn is not None else 10 ** 9, up if up is not None else 10 ** 9))
            for v in VAR:
                pnl, j, nf, worst, why = grid(h, l, c, P, i, v[0], v[1], v[2], v[3], SZ, COST, SLIP); R[v].append((int(t), ci, pnl, t0 + j, nf, worst, why))
    F = np.array(first); print('сигналів %d. За 90 діб: спершу −30%% (раніше за +40%%): %.0f%%; спершу +40%%: %.0f%%; ні те, ні те: %.0f%%. Із тих, що сходили на −30%%, потім дійшли до +40%% від ціни сигналу: %.0f%%' % (
        len(F), (F[:, 0] < F[:, 1]).mean() * 100, (F[:, 1] < F[:, 0]).mean() * 100, ((F[:, 0] > 10 ** 8) & (F[:, 1] > 10 ** 8)).mean() * 100, ((F[:, 0] < F[:, 1]) & (F[:, 1] < 10 ** 9)).sum() / max((F[:, 0] < F[:, 1]).sum(), 1) * 100))
    tk = slots(RA); a0, a1, add, aw, n0, n1, days, win = stats(tk); print('\nA нинішній L1 із $2,000 на угоду: угод %d / %d | $ %+.0f / %+.0f | просадка $%.0f | найгірша угода $%.0f | плюсових %.0f%% | діб в угоді %.1f' % (n0, n1, a0, a1, add, aw, win * 100, days))
    for hold in (720, 2160):
        for stop in (0., .8):
            print('\nСтрок %d діб, %s — $ навчання / останній рік (просадка; найгірша угода; угод):' % (hold // 24, 'без стопа' if not stop else 'аварійний стоп −80%'))
            for d in (.2, .3, .4):
                out = '   докупівлі на −%d%% і −%d%%:' % (d * 100, 2 * d * 100)
                for X in (.2, .3, .4, .6):
                    tk = slots(R[(d, X, hold, stop)]); g0, g1, dd, w, m0, m1, days, win = stats(tk); better = g0 > a0 and g1 > a1 and dd <= add
                    out += ' | тейк %d%%: %+6.0f / %+6.0f (%5.0f; %5.0f; %d)%s' % (X * 100, g0, g1, dd, w, m0 + m1, '*' if better else '')
                print(out)
    v = (.3, .4, 2160, 0.); tk = slots(R[v]); a = np.array([(x[2], x[4], x[5], x[6], x[3] - x[0]) for x in tk]); g0, g1, dd, w, m0, m1, days, win = stats(tk)
    print('\nВаріант користувача (докупівлі −30%% і −60%%, тейк 40%%, без стопа, 90 діб): угод %d / %d, $ %+.0f / %+.0f, просадка $%.0f, плюсових %.0f%%, діб в угоді %.1f' % (m0, m1, g0, g1, dd, win * 100, days))
    print('   вихід: тейк %.0f%%, за часом %.0f%% (з них у мінус %.0f%%, середній мінус $%.0f) | докупівель: жодної %.0f%%, одна %.0f%%, дві %.0f%% | найгірша угода $%.0f | найбільший паперовий мінус усередині угоди: медіана $%.0f, найгірший $%.0f' % (
        (a[:, 3] == 1).mean() * 100, (a[:, 3] == 0).mean() * 100, ((a[:, 3] == 0) & (a[:, 0] < 0)).sum() / max((a[:, 3] == 0).sum(), 1) * 100, a[(a[:, 3] == 0) & (a[:, 0] < 0), 0].mean() if ((a[:, 3] == 0) & (a[:, 0] < 0)).any() else 0,
        (a[:, 1] == 0).mean() * 100, (a[:, 1] == 1).mean() * 100, (a[:, 1] == 2).mean() * 100, a[:, 0].min(), np.median(a[:, 2]), a[:, 2].min()))
    for nf in (0, 1, 2):
        q = a[a[:, 1] == nf]
        if len(q):
            print('   докупівель %d: угод %d, у середньому $%+.0f, плюсових %.0f%%' % (nf, len(q), q[:, 0].mean(), (q[:, 0] > 0).mean() * 100))
