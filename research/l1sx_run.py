"""L1SX (HYPOTHESES.md 12.12.2026): сітка «стоп × тейк» для всіх сигналів L1, 8 місць × $750. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/l1sx_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np
import st_lib as S, l1a_run as A

HOLD, USD = 720, 750
VAR = [(float(a), float(b)) for a, b in (x.split(":") for x in os.environ["L1SX_VAR"].split(","))] if os.environ.get("L1SX_VAR") else [(st, tp) for st in (.30, .40, .50, .60) for tp in (1.0, 1.2, 1.5)]


def sim(h, l, c, P, i, st, tp):
    n = len(c); e = c[i]; end = min(i + HOLD, n - 1); why = 'час'; j = end; px = c[end]
    for q in range(i + 1, end + 1):
        if not (l[q] > 0):
            continue
        if l[q] <= e * (1 - st):
            why = 'стоп'; j = q; px = e * (1 - st); break
        if h[q] >= e * (1 + tp):
            why = 'тейк'; j = q; px = e * (1 + tp); break
    return USD * (px / e - 1) - S.COST * USD - USD * (P[j] - P[i]) - (S.SLIP * USD if why == 'стоп' else 0), j, why


if __name__ == '__main__':
    assert S.CG3
    H = A.load(); E = A.ev_bot(H, A.mask(H, om=.4)); names = S.all_names(); R = {v: [] for v in VAR}
    for ci, g in E.groupby('ci'):
        df = S.load_st(names[ci]); df = df.loc[:df.c.last_valid_index()]; h, l, c = (df[x].values.astype(float) for x in ('h', 'l', 'c')); P = np.cumsum(np.nan_to_num(df.fr.values)); t0 = int(df.index[0]); n = len(c)
        for t in g.t.values:
            i = int(t) - t0
            if i + 3 >= n or i < 200 or not (c[i] > 0):
                continue
            for v in VAR:
                x = sim(h, l, c, P, i, *v); R[v].append((int(t), ci, x[0], t0 + x[1], x[2]))
    split = int(np.median([x[0] for x in R[VAR[0]]])); ref = None
    for v in VAR:
        op = []; tk = []
        for t, ci, pnl, e, why in sorted(R[v]):
            op = [(ee, cc) for ee, cc in op if ee > t]
            if len(op) >= 8 or any(cc == ci for ee, cc in op):
                continue
            op.append((e, ci)); tk.append((t, pnl, e, why))
        a = np.array([(x[0], x[1], x[2]) for x in tk], float); h2 = a[:, 0] >= split; o = np.argsort(a[:, 2]); eq = np.cumsum(a[o, 1]); dd = (np.maximum.accumulate(np.r_[0, eq]) - np.r_[0, eq]).max(); u = (a[~h2, 1].sum(), a[h2, 1].sum())
        if ref is None:
            ref = (u, dd); mark = '  (зараз)'
        else:
            mark = '  ← КРАЩЕ' if u[0] > ref[0][0] and u[1] > ref[0][1] and dd <= 1.25 * ref[1] else ''
        print('стоп %2.0f%% / тейк %3.0f%% | угод %3d | $ %+6.0f / %+6.0f | просадка $%5.0f | стопів %2.0f%%, тейків %2.0f%%, за часом %2.0f%% | найгірша $%+4.0f, усі 8 стопів −$%4.0f%s' % (
            v[0] * 100, v[1] * 100, len(tk), u[0], u[1], dd, np.mean([x[3] == 'стоп' for x in tk]) * 100, np.mean([x[3] == 'тейк' for x in tk]) * 100, np.mean([x[3] == 'час' for x in tk]) * 100, a[:, 1].min(), 8 * USD * (v[0] + .0055), mark))
