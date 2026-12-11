"""L1D (HYPOTHESES.md 11.12.2026): вхід L1 лімітною заявкою нижче ціни сигналу. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/l1d_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np
import st_lib as S, l1a_run as A

ST, TP, HOLD = .30, 1.0, 720


def sim(h, l, c, P, j, p, same):
    """Позиція з ціною входу p від години j (same=True — у годину виконання можливий і стоп). Повертає (результат, година виходу)."""
    n = len(c)
    if same and l[j] <= p * (1 - ST):
        return -ST - S.SLIP - S.COST, j
    end = min(j + HOLD, n - 1)
    for q in range(j + 1, end + 1):
        if l[q] > 0 and l[q] <= p * (1 - ST):
            return -ST - S.SLIP - S.COST - (P[q] - P[j]), q
        if h[q] > 0 and h[q] >= p * (1 + TP):
            return TP - S.COST - (P[q] - P[j]), q
    return c[end] / p - 1 - S.COST - (P[end] - P[j]), end


if __name__ == '__main__':
    assert S.CG3
    H = A.load(); E = A.ev_bot(H, A.mask(H, om=0.4)); names = S.all_names(); VAR = [('A по ринку (як зараз)', 0, 0, None)] + [('лімітка −%d%%, %d год' % (x * 100, w), x, w, None) for x in (.05, .10, .15) for w in (24, 72)] + [('D: −10% / 72 год лише після росту >= +50% за тиждень', .10, 72, .5)]
    R = {v[0]: [] for v in VAR}
    for ci, g in E.groupby('ci'):
        df = S.load_st(names[ci]); df = df.loc[:df.c.last_valid_index()]; h, l, c = (df[x].values.astype(float) for x in ('h', 'l', 'c')); P = np.cumsum(np.nan_to_num(df.fr.values)); t0 = int(df.index[0]); n = len(c)
        for t in g.t.values:
            i = int(t) - t0
            if i + 2 >= n or i < 170 or not (c[i] > 0):
                continue
            e = c[i]; rA, jA = sim(h, l, c, P, i, e, False); r7 = c[i] / c[i - 168] - 1 if c[i - 168] > 0 else 0
            for nm, x, w, cond in VAR:
                if x == 0 or (cond is not None and r7 < cond):
                    R[nm].append((int(t), ci, rA, t0 + jA, True, rA)); continue
                p = e * (1 - x); j = next((q for q in range(i + 1, min(i + w, n - 1) + 1) if l[q] > 0 and l[q] <= p), None)
                if j is None:
                    R[nm].append((int(t), ci, np.nan, 0, False, rA)); continue
                r, je = sim(h, l, c, P, j, p, True); R[nm].append((t0 + j, ci, r, t0 + je, True, rA))
    base = None
    for nm, x, w, cond in VAR:
        rows = sorted(q for q in R[nm] if q[4]); miss = np.array([q[5] for q in R[nm] if not q[4]]); op = []; take = []
        for t, ci, r, e, _, _ in rows:
            op = [(ee, cc) for ee, cc in op if ee > t]
            if len(op) >= 8 or any(cc == ci for ee, cc in op):
                continue
            op.append((e, ci)); take.append((t, r))
        T = np.array(take); te = T[:, 0] >= S.T_L; r = T[:, 1]; usd = (r[~te].sum() * 750, r[te].sum() * 750)
        if base is None:
            base = (usd, r[~te].mean(), r[te].mean())
        better = usd[0] >= base[0][0] and usd[1] >= 1.1 * base[0][1] and r[~te].mean() > base[1] and r[te].mean() > base[2] and np.sort(r)[:-3].mean() > 0
        print('%-52s виконано %3.0f%% | угод %3d / %3d | на угоду %+6.2f / %+6.2f%% | $ %+7.0f / %+7.0f | стопів %2.0f%%, тейків %2.0f%% | пропущені дали б по ринку %s%s' % (
            nm, len(rows) / len(R[nm]) * 100, (~te).sum(), te.sum(), r[~te].mean() * 100, r[te].mean() * 100, usd[0], usd[1], (r <= -.29).mean() * 100, (r >= .95).mean() * 100,
            '%+.1f%% (n %d, тейків %.0f%%)' % (miss.mean() * 100, len(miss), (miss >= .95).mean() * 100) if len(miss) else '—', '' if x == 0 else ('  ← КРАЩЕ' if better else '  — не краще')))
