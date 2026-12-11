"""LFE (HYPOTHESES.md 11.12.2026): варіанти раннього входу LF з місцями. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/lfe_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np
import st_lib as S, ws2_search as W, dx_run as DX

if __name__ == '__main__':
    assert S.CG3
    X, OL, OS, ci, t = W.load(); del OL, OS; names = S.all_names(); nn = lambda k, d: np.nan_to_num(X[k], nan=d)
    base = (nn('loi', np.inf) <= 6.5383) & (nn('lcap', np.inf) <= 8.01); r168 = nn('r168', 0.0); cache = {}

    def events(thr, extra=None, fresh=False):
        m = base & (nn('fsum168', -np.inf) >= thr); idx = S.dedup_rows(ci, t, np.flatnonzero(m), 168); keep = np.ones(len(idx), bool)
        if fresh:                                                  # по монеті не було сигналу попередні 30 діб
            for k in range(1, len(idx)):
                if ci[idx[k]] == ci[idx[k - 1]] and t[idx[k]] - t[idx[k - 1]] < 720:
                    keep[k] = False
        if extra is not None:
            keep &= extra[idx]
        rows = []
        for i in idx[keep]:
            c = int(ci[i])
            if c not in cache:
                df = S.load_st(names[c]); df = df.loc[:df.c.last_valid_index()]; cache[c] = (df.h.values.astype(float), df.l.values.astype(float), df.c.values.astype(float), np.cumsum(np.nan_to_num(df.fr.values)), int(df.index[0]))
            h, l, cc, P, t0 = cache[c]; j0 = int(t[i]) - t0; r, j = DX.dyn(h, l, cc, P, j0, 1, .5, 1., 720, 0, 0, 0, S.COST, S.SLIP, True)
            if np.isfinite(r):
                rows.append((int(t[i]), c, r, int(t[i]) + (j - j0 if j > j0 else 720)))
        return sorted(rows)

    def sim(rows, SL):
        op = []; tk = []
        for tt, c, r, e in rows:
            op = [(ee, cc) for ee, cc in op if ee > tt]
            if len(op) >= SL or any(cc == c for ee, cc in op):
                continue
            op.append((e, c)); tk.append((tt, r))
        a = np.array(tk); y = np.where(a[:, 0] < S.T_Y2, 0, np.where(a[:, 0] < S.T_L, 1, 2)); return a[:, 1], y

    A = {}
    for lab, rows in (('A як зараз', events(.287)), ('B лише свіжі (30 діб без сигналу)', events(.287, fresh=True)), ('C ціна за 7 діб < +30%', events(.287, extra=r168 < .30)), ('C ціна за 7 діб < +50%', events(.287, extra=r168 < .50)),
                      ('D поріг фандингу 0.20%', events(.20)), ('D поріг фандингу 0.15%', events(.15)), ('B+D свіжі, поріг 0.20%', events(.20, fresh=True))):
        out = '%-34s сигналів %4d' % (lab, len(rows))
        for SL in (6, 12):
            r, y = sim(rows, SL); usd = [r[y == q].sum() * 150 for q in (0, 1, 2)]; m2 = r[y == 2].mean() * 100; w3 = np.sort(r)[:-3].mean() * 100
            if SL not in A:
                A[SL] = (usd, m2); mark = ''
            else:
                mark = '  ← КРАЩЕ' if all(u > b for u, b in zip(usd, A[SL][0])) and m2 >= A[SL][1] and w3 > 0 else ''
            out += ' | %2d місць: угод %3d, на угоду %+5.1f%% (останній рік %+5.1f%%), $ %+5.0f / %+5.0f / %+5.0f = %+6.0f%s' % (SL, len(r), r.mean() * 100, m2, usd[0], usd[1], usd[2], sum(usd), mark)
        print(out)
