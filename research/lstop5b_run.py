"""LSTOP5, перевірка сусідів (HYPOTHESES.md 12.12.2026): стоп від першої зупинки після вершини; сітка множника і вікна. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/lstop5b_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np
import st_lib as S, l1a_run as A, lstop_run as L

WIN = [(8, .06), (12, .08), (24, .10)]; KS = [.62, .66, .70, .74, .78]


def stall(h, l, c, i, w, rng):
    a = max(0, i - 719); it = a + int(np.nanargmax(h[a:i + 1]))
    for j in range(it + 1, i - w + 2):
        m = np.nanmean(c[j:j + w])
        if m > 0 and (np.nanmax(h[j:j + w]) - np.nanmin(l[j:j + w])) / m <= rng:
            return float(m)
    return np.nan


def slots(rows, split):
    op = []; tk = []
    for t, ci, pnl, e in sorted(rows):
        op = [(ee, cc) for ee, cc in op if ee > t]
        if len(op) >= 8 or any(cc == ci for ee, cc in op):
            continue
        op.append((e, ci)); tk.append((t, pnl, e))
    a = np.array(tk, float); h2 = a[:, 0] >= split; o = np.argsort(a[:, 2]); eq = np.cumsum(a[o, 1]); return a[~h2, 1].sum(), a[h2, 1].sum(), (np.maximum.accumulate(np.r_[0, eq]) - np.r_[0, eq]).max(), len(a)


if __name__ == '__main__':
    assert S.CG3
    H = A.load(); E = A.ev_bot(H, A.mask(H, om=.4)); names = S.all_names(); R = {('b', 0, 0): []}; R.update({(w, r, k): [] for w, r in WIN for k in KS})
    for ci, g in E.groupby('ci'):
        df = S.load_st(names[ci]); df = df.loc[:df.c.last_valid_index()]; h, l, c = (df[x].values.astype(float) for x in ('h', 'l', 'c')); P = np.cumsum(np.nan_to_num(df.fr.values)); t0 = int(df.index[0]); n = len(c)
        for t in g.t.values:
            i = int(t) - t0
            if i + 3 >= n or i < 200 or not (c[i] > 0):
                continue
            e = c[i]; x = L.sim(h, l, c, P, i, L.BST, 750.0); R[('b', 0, 0)].append((int(t), ci, x[0], t0 + x[1]))
            for w, r in WIN:
                lv = stall(h, l, c, i, w, r)
                for k in KS:
                    s = L.BST if not np.isfinite(lv) else float(np.clip(1 - lv * k * .98 / e, .15, .45)); x = L.sim(h, l, c, P, i, s, 750.0); R[(w, r, k)].append((int(t), ci, x[0], t0 + x[1]))
    split = int(np.median([x[0] for x in R[('b', 0, 0)]])); b = slots(R[('b', 0, 0)], split); print('база 34%%: $ %+.0f / %+.0f, просадка $%.0f' % b[:3]); good = 0
    for w, r in WIN:
        out = []
        for k in KS:
            u = slots(R[(w, r, k)], split); ok = u[0] > b[0] and u[1] > b[1]; good += ok; out.append('×%.2f: %+6.0f / %+6.0f, просадка %4.0f%s' % (k, u[0] - b[0], u[1] - b[1], u[2], ' ✓' if ok else ''))
        print('вікно %2d год, розмах %2.0f%% | різниця з базою, $ | ' % (w, r * 100) + ' | '.join(out))
    print('кращі за базу в обох половинах: %d із 15' % good)
