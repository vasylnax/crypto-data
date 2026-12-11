"""LF3 (HYPOTHESES.md 11.12.2026): довший вихід для LF, 6 місць по $150. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/lf3_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, cgx_run as G, dx_run as DX

VAR = (('50 / 100 / 30 діб (зараз)', .5, 1., 720), ('50 / 200 / 60 діб', .5, 2., 1440), ('50 / 300 / 60 діб', .5, 3., 1440), ('70 / 300 / 60 діб', .7, 3., 1440), ('50 / 300 / 90 діб', .5, 3., 2160)); SLOTS, USD = 6, 150

if __name__ == '__main__':
    assert S.CG3
    T = G.trades()['LF лонг'].sort_values(['t', 's']).reset_index(drop=True); R = {v[0]: np.full(len(T), np.nan) for v in VAR}; D = {v[0]: np.zeros(len(T), np.int64) for v in VAR}
    for s, ix in T.groupby('s').indices.items():
        df = S.load_st(s); df = df.loc[:df.c.last_valid_index()]; h, l, c = (df[x].values.astype(float) for x in ('h', 'l', 'c')); P = np.cumsum(np.nan_to_num(df.fr.values)); t0 = int(df.index[0])
        for k in ix:
            i = int(T.t.values[k]) - t0
            for nm, st, tp, hd in VAR:
                r, j = DX.dyn(h, l, c, P, i, 1, st, tp, hd, 0, 0, 0, S.COST, S.SLIP, True); R[nm][k] = r; D[nm][k] = (j - i) if j > i else hd
    t = T.t.values; s = T.s.values; yr = np.where(t < S.T_Y2, 0, np.where(t < S.T_L, 1, 2)); print('сигналів LF: %d (по роках %s)' % (len(T), np.bincount(yr).tolist())); base = None
    for nm, st, tp, hd in VAR:
        r = R[nm]; d = D[nm]; open_ = []; take = []
        for k in range(len(T)):
            if not np.isfinite(r[k]):
                continue
            open_ = [(e, c) for e, c in open_ if e > t[k]]
            if len(open_) >= SLOTS or any(c == s[k] for e, c in open_):
                continue
            open_.append((t[k] + d[k], s[k])); take.append(k)
        k = np.array(take); x = r[k]; y = yr[k]; usd = [x[y == q].sum() * USD for q in (0, 1, 2)]; srt = np.sort(x)
        if base is None:
            base = usd
        better = all(u > b for u, b in zip(usd, base)) and usd[2] >= 1.2 * base[2] and srt[:-3].mean() > 0
        print('%-26s угод %4d (%3d / %3d / %3d) | на угоду %+6.2f%% (%+6.2f / %+6.2f / %+6.2f) | $ по роках %+6.0f / %+6.0f / %+6.0f, разом %+6.0f | без 3 найкращих %+5.2f%% | плюсових %2.0f%%, стопів %2.0f%%, тейків %2.0f%% | діб в угоді %4.1f%s' % (
            nm, len(k), (y == 0).sum(), (y == 1).sum(), (y == 2).sum(), x.mean() * 100, x[y == 0].mean() * 100, x[y == 1].mean() * 100, x[y == 2].mean() * 100, usd[0], usd[1], usd[2], sum(usd), srt[:-3].mean() * 100,
            (x > 0).mean() * 100, (x <= -st + .01).mean() * 100, (x >= tp - .01).mean() * 100, d[k].mean() / 24, '' if nm == VAR[0][0] else ('  ← КРАЩИЙ за нинішній' if better else '  — не кращий')))
        ns = {q: x[y == q] for q in (0, 1, 2)}
    v0 = R[VAR[0][0]]; ok = np.isfinite(v0)
    print('без обмеження місць (усі сигнали):', ' | '.join('%s: %+.2f%% (останній рік %+.2f%%)' % (nm, np.nanmean(R[nm]) * 100, np.nanmean(R[nm][yr == 2]) * 100) for nm, *_ in VAR))
