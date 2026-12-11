"""L1Z (HYPOTHESES.md 11.12.2026): L1 на монетах «×3+ від мінімуму 90 діб» — ширший стоп і одна докупівля. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/l1z_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np
import st_lib as S, l1a_run as A

HOLD = 720
# назва: (сума першого входу, стоп, докупівля на −d (0 — немає), тейк від середньої (True) чи від першого входу)
VAR = [('як зараз ($750, стоп 30%)', 750, .30, 0, True), ('стоп 40%', 750, .40, 0, True), ('стоп 50%', 750, .50, 0, True), ('база для докупівель: $1,500 одразу, стоп 30%', 1500, .30, 0, True),
       ('докупівля $750 на −20%, стоп −40%, тейк від середньої', 750, .40, .20, True), ('докупівля $750 на −30%, стоп −50%, тейк від середньої', 750, .50, .30, True),
       ('докупівля $750 на −20%, стоп −40%, тейк від входу', 750, .40, .20, False), ('докупівля $750 на −30%, стоп −50%, тейк від входу', 750, .50, .30, False)]


def sim(h, l, c, P, i, usd, st, d, avg_tp):
    n = len(c); e = c[i]; end = min(i + HOLD, n - 1); q1 = usd / e; q2 = 0.0; f2 = 0.0; t2 = i; why = 'час'; j = end; px = c[end]
    for q in range(i + 1, end + 1):
        lo, hi = l[q], h[q]; filled = False
        if not (lo > 0):
            continue
        if d and q2 == 0 and lo <= e * (1 - d):
            f2 = e * (1 - d); q2 = 750 / f2; t2 = q; filled = True
        if lo <= e * (1 - st):
            why = 'стоп'; j = q; px = e * (1 - st); break
        tgt = ((q1 * e + q2 * f2) / (q1 + q2) if avg_tp else e) * 2.0
        if not filled and hi >= tgt:
            why = 'тейк'; j = q; px = tgt; break
    pnl = q1 * (px - e) - S.COST * usd - usd * (P[j] - P[i]) - (S.SLIP * usd if why == 'стоп' else 0)
    if q2:
        pnl += q2 * (px - f2) - S.COST * 750 - 750 * (P[j] - P[t2]) - (S.SLIP * 750 if why == 'стоп' else 0)
    return pnl, j, why, q2 > 0


if __name__ == '__main__':
    assert S.CG3
    H = A.load(); E = A.ev_bot(H, A.mask(H, om=.4)); names = S.all_names(); R = {v[0]: [] for v in VAR}
    for ci, g in E.groupby('ci'):
        df = S.load_st(names[ci]); df = df.loc[:df.c.last_valid_index()]; h, l, c = (df[x].values.astype(float) for x in ('h', 'l', 'c')); P = np.cumsum(np.nan_to_num(df.fr.values)); t0 = int(df.index[0]); n = len(c)
        for t in g.t.values:
            i = int(t) - t0
            if i + 3 >= n or i < 200 or not (c[i] > 0):
                continue
            lo90 = np.nanmin(l[max(0, i - 2159):i + 1]); hi3 = lo90 > 0 and c[i] / lo90 - 1 >= 2.0; b = sim(h, l, c, P, i, 750, .30, 0, True)
            for nm, usd, st, d, av in VAR:
                x = sim(h, l, c, P, i, usd, st, d, av) if hi3 else b; R[nm].append((int(t), ci, x[0], t0 + x[1], x[2], x[3], hi3))
    split = int(np.median([x[0] for x in R[VAR[0][0]]])); ref = {}
    print('сигналів L1: %d, із них ×3+ від мінімуму 90 діб: %d' % (len(R[VAR[0][0]]), sum(x[6] for x in R[VAR[0][0]])))
    for nm, usd, st, d, av in VAR:
        op = []; tk = []
        for t, ci, pnl, e, why, add, hi3 in sorted(R[nm]):
            op = [(ee, cc) for ee, cc in op if ee > t]
            if len(op) >= 8 or any(cc == ci for ee, cc in op):
                continue
            op.append((e, ci)); tk.append((t, pnl, e, why, add, hi3))
        a = np.array([(x[0], x[1], x[2], x[5]) for x in tk], float); h2 = a[:, 0] >= split; o = np.argsort(a[:, 2]); eq = np.cumsum(a[o, 1]); dd = (np.maximum.accumulate(np.r_[0, eq]) - np.r_[0, eq]).max(); u = (a[~h2, 1].sum(), a[h2, 1].sum())
        s3 = a[:, 3] > 0; w3 = [x for x in tk if x[5]]; key = 1500 if (usd == 1500 or d) else 750
        if nm.startswith('як зараз') or nm.startswith('база'):
            ref[key] = (u, dd); mark = ''
        else:
            mark = '  ← КРАЩЕ' if u[0] > ref[key][0][0] and u[1] > ref[key][0][1] and dd <= ref[key][1] else '  — не краще'
        print('%-52s $ %+6.0f / %+6.0f | просадка $%5.0f | монети ×3+: угод %2d / %2d, на угоду $%+5.0f / $%+5.0f, найгірша $%+5.0f, стоп %2.0f%%, тейк %2.0f%%, з докупівлею %2.0f%%%s' % (
            nm, u[0], u[1], dd, (s3 & ~h2).sum(), (s3 & h2).sum(), a[s3 & ~h2, 1].mean(), a[s3 & h2, 1].mean(), a[s3, 1].min(), np.mean([x[3] == 'стоп' for x in w3]) * 100, np.mean([x[3] == 'тейк' for x in w3]) * 100, np.mean([x[4] for x in w3]) * 100, mark))
