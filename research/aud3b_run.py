"""AUD-3b (HYPOTHESES.md 11.12.2026): вихід L1 за падінням OI; описово — L1 за висотою над мінімумом 90 діб і давністю мінімуму (питання про EDEN).
ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/aud3b_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np
import st_lib as S, l1a_run as A

ST, TP, HOLD = .30, 1.0, 720

if __name__ == '__main__':
    assert S.CG3
    H = A.load(); E = A.ev_bot(H, A.mask(H, om=.4)); names = S.all_names(); KS = (0, .5, .6, .7); R = {k: [] for k in KS}; cell = []
    for ci, g in E.groupby('ci'):
        df = S.load_st(names[ci]); df = df.loc[:df.c.last_valid_index()]; h, l, c, oi = (df[x].values.astype(float) for x in ('h', 'l', 'c', 'oi')); P = np.cumsum(np.nan_to_num(df.fr.values)); t0 = int(df.index[0]); n = len(c)
        for t in g.t.values:
            i = int(t) - t0
            if i + 3 >= n or i < 200 or not (c[i] > 0):
                continue
            e = c[i]; end = min(i + HOLD, n - 1); base = None
            for k in KS:
                why = 'час'; j = end; px = c[end]
                for q in range(i + 1, end + 1):
                    if l[q] > 0 and l[q] <= e * (1 - ST):
                        why = 'стоп'; j = q; px = e * (1 - ST); break
                    if h[q] >= e * (1 + TP):
                        why = 'тейк'; j = q; px = e * (1 + TP); break
                    if k and q >= i + 24 and oi[i] > 0 and oi[q] > 0 and oi[q] <= k * oi[i]:
                        why = 'OI'; j = q; px = c[q]; break
                r = px / e - 1 - S.COST - (S.SLIP if why == 'стоп' else 0) - (P[j] - P[i]); R[k].append((int(t), ci, r, t0 + j, why))
                if k == 0:
                    base = (r, why)
            a = max(0, i - 2159); lo = np.nanmin(l[a:i + 1]); jlo = a + int(np.nanargmin(l[a:i + 1])); cell.append((int(t), c[i] / lo - 1 if lo > 0 else np.nan, (i - jlo) / 24, base[0], base[1], c[i] / c[i - 168] - 1 if c[i - 168] > 0 else np.nan))
    split = int(np.median([x[0] for x in R[0]])); base = None
    for k in KS:
        rows = sorted(R[k]); op = []; tk = []
        for t, ci, r, e, why in rows:
            op = [(ee, cc) for ee, cc in op if ee > t]
            if len(op) >= 8 or any(cc == ci for ee, cc in op):
                continue
            op.append((e, ci)); tk.append((t, r, e, why))
        a = np.array([(x[0], x[1], x[2]) for x in tk]); h2 = a[:, 0] >= split; o = np.argsort(a[:, 2]); eq = np.cumsum(a[o, 1] * 750); dd = (np.maximum.accumulate(np.r_[0, eq]) - np.r_[0, eq]).max(); u = (a[~h2, 1].sum() * 750, a[h2, 1].sum() * 750); wh = [x[3] for x in tk]
        if base is None:
            base = (u, dd)
        print('%-26s угод %3d / %3d | на угоду %+6.2f / %+6.2f%% | $ %+6.0f / %+6.0f | просадка $%5.0f | стоп %2.0f%%, тейк %2.0f%%, вихід за OI %2.0f%%%s' % (
            'як зараз' if not k else 'вихід, якщо OI <= %.0f%% від входу' % (k * 100), (~h2).sum(), h2.sum(), a[~h2, 1].mean() * 100, a[h2, 1].mean() * 100, u[0], u[1], dd, np.mean([x == 'стоп' for x in wh]) * 100, np.mean([x == 'тейк' for x in wh]) * 100,
            np.mean([x == 'OI' for x in wh]) * 100, '' if not k else ('  ← КРАЩЕ' if u[0] > base[0][0] and u[1] > base[0][1] and dd <= base[1] else '  — не краще')))
    D = np.array([(x[0], x[1], x[2], x[3], x[4] == 'стоп', x[4] == 'тейк', x[5]) for x in cell], float); h2 = D[:, 0] >= split
    print('\nL1 за висотою над мінімумом 90 діб і давністю мінімуму (усі сигнали, без місць; перша / друга половина):')
    for lab, m in (('до ×2 від мінімуму', D[:, 1] < 1.0), ('×2…×3', (D[:, 1] >= 1.0) & (D[:, 1] < 2.0)), ('×3 і більше — усі', D[:, 1] >= 2.0), ('  ×3+, мінімум був <= 10 діб тому (як EDEN)', (D[:, 1] >= 2.0) & (D[:, 2] <= 10)),
                   ('  ×3+, мінімум 10–30 діб тому', (D[:, 1] >= 2.0) & (D[:, 2] > 10) & (D[:, 2] <= 30)), ('  ×3+, мінімум понад 30 діб тому', (D[:, 1] >= 2.0) & (D[:, 2] > 30)), ('×3+ і за останні 7 діб >= +100%', (D[:, 1] >= 2.0) & (D[:, 6] >= 1.0))):
        a = m & ~h2; b = m & h2
        print('   %-44s n %3d / %3d | на угоду %+6.1f / %+6.1f%% | стоп %2.0f / %2.0f%% | тейк %2.0f / %2.0f%%' % (lab, a.sum(), b.sum(), D[a, 3].mean() * 100 if a.sum() else np.nan, D[b, 3].mean() * 100 if b.sum() else np.nan,
                                                                                                         D[a, 4].mean() * 100 if a.sum() else np.nan, D[b, 4].mean() * 100 if b.sum() else np.nan, D[a, 5].mean() * 100 if a.sum() else np.nan, D[b, 5].mean() * 100 if b.sum() else np.nan))
