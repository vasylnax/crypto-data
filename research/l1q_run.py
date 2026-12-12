"""L1Q (HYPOTHESES.md 12.12.2026): L1 по кварталах, стоп 30 проти 40, тейк 100, 8 місць × $750. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/l1q_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, l1a_run as A, l1sx_run as X

if __name__ == '__main__':
    assert S.CG3
    H = A.load(); E = A.ev_bot(H, A.mask(H, om=.4)); names = S.all_names(); R = {.30: [], .40: []}
    for ci, g in E.groupby('ci'):
        df = S.load_st(names[ci]); df = df.loc[:df.c.last_valid_index()]; h, l, c = (df[x].values.astype(float) for x in ('h', 'l', 'c')); P = np.cumsum(np.nan_to_num(df.fr.values)); t0 = int(df.index[0]); n = len(c)
        for t in g.t.values:
            i = int(t) - t0
            if i + 3 >= n or i < 200 or not (c[i] > 0):
                continue
            for st in R:
                x = X.sim(h, l, c, P, i, st, 1.0); R[st].append((int(t), ci, x[0], t0 + x[1], x[2]))
    T = {}
    for st in R:
        op = []; tk = []
        for t, ci, pnl, e, why in sorted(R[st]):
            op = [(ee, cc) for ee, cc in op if ee > t]
            if len(op) >= 8 or any(cc == ci for ee, cc in op):
                continue
            op.append((e, ci)); tk.append((t, pnl, why))
        d = pd.DataFrame(tk, columns=['t', 'pnl', 'why']); d['q'] = pd.to_datetime(d.t * 3600, unit='s').dt.to_period('Q').astype(str); T[st] = d
    sg = pd.DataFrame(R[.30], columns=['t', 'ci', 'pnl', 'e', 'why']); sg['q'] = pd.to_datetime(sg.t * 3600, unit='s').dt.to_period('Q').astype(str); win = 0; cnt = 0
    for q in sorted(T[.30].q.unique()):
        a = T[.30][T[.30].q == q]; b = T[.40][T[.40].q == q]; s = sg[sg.q == q]
        if len(a) >= 10:
            cnt += 1; win += b.pnl.sum() > a.pnl.sum()
        print('%s | сигналів %4d на %3d монетах | стоп 30: угод %3d, $%+6.0f, на угоду %+5.1f%%, стопів %2.0f%%, тейків %2.0f%% | стоп 40: угод %3d, $%+6.0f, на угоду %+5.1f%%, стопів %2.0f%%, тейків %2.0f%%' % (
            q, len(s), s.ci.nunique(), len(a), a.pnl.sum(), a.pnl.mean() / 7.5, (a.why == 'стоп').mean() * 100, (a.why == 'тейк').mean() * 100, len(b), b.pnl.sum(), b.pnl.mean() / 7.5 if len(b) else 0, (b.why == 'стоп').mean() * 100, (b.why == 'тейк').mean() * 100))
    qs = sorted(T[.30].q.unique())[-4:]; print('кварталів із 10+ угодами: %d, стоп 40 кращий у %d; останні чотири квартали: стоп 30 $%+.0f, стоп 40 $%+.0f' % (cnt, win, T[.30][T[.30].q.isin(qs)].pnl.sum(), T[.40][T[.40].q.isin(qs)].pnl.sum()))
