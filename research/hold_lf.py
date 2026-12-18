"""HOLD → LF з місцями (HYPOTHESES.md 17.12.2026): пропуск сигналів LF за складом власників. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/hold_lf.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, ws2_search as W, rob_run as RB

if __name__ == '__main__':
    assert S.CG3
    C = RB.cands(); C = C[C.k == 'LF'].copy(); X, OL, OS, ci, t = W.load(); del OL, OS, X; Z = np.load('/tmp/ws3/%s.npz' % os.environ.get('HOLD_SET', 'hold')); names = S.all_names(); pos = {s: i for i, s in enumerate(names)}
    a_ = np.searchsorted(ci, np.arange(len(names)), 'left'); b_ = np.searchsorted(ci, np.arange(len(names)), 'right'); cex = np.full(len(C), np.nan); top1 = np.full(len(C), np.nan)
    for k, (s, tt) in enumerate(zip(C.s.values, C.t.values)):
        c = pos[s]; j = a_[c] + np.searchsorted(t[a_[c]:b_[c]], tt, 'right') - 1
        if j >= a_[c]:
            cex[k] = Z['cex'][j]; top1[k] = Z['top1'][j]
    C['cex'] = cex; C['top1'] = top1; have = np.isfinite(cex)
    print('сигналів LF %d, з даними про власників %d (%.0f%%); з них: біржі < 0.126 — %d, найбільша адреса > 0.344 — %d, будь-що — %d' % (len(C), have.sum(), have.mean() * 100, (cex < .126).sum(), (top1 > .344).sum(), ((cex < .126) | (top1 > .344)).sum()))
    RB.CFG['LF'] = dict(RB.CFG['LF'], usd=150, slots=12)
    def show(lab, D):
        res = []
        for sd in range(5):
            T, _ = RB.run(D, ['LF'], (), sd); pnl = T.r.values * 150; y = np.where(T.t.values < S.T_Y2, 0, np.where(T.t.values < S.T_L, 1, 2)); o = np.argsort(T.tx.values); eq = np.cumsum(pnl[o])
            res.append([(y == k).sum() for k in range(3)] + [pnl[y == k].sum() for k in range(3)] + [(np.maximum.accumulate(eq) - eq).max(), T.r.mean() * 100, (T.r <= -.45).mean() * 100, (T.r >= .9).mean() * 100])
        m = np.median(np.array(res, float), 0)
        print('%-34s угод %3.0f / %3.0f / %3.0f | $ %+6.0f / %+6.0f / %+6.0f (навчання %+6.0f, останній рік %+6.0f) | просадка $%4.0f | на угоду %+5.1f%%, стопів %2.0f%%, тейків %2.0f%%' % (lab, *m[:6], m[3] + m[4], m[5], *m[6:]))
    show('LF як зараз (12 × $150)', C); show('A: без «на біржах < 0.126»', C[~(C.cex < .126)]); show('B: без «найбільша адреса > 0.344»', C[~(C.top1 > .344)]); show('C: без обох', C[~((C.cex < .126) | (C.top1 > .344))])
    for lab, m in (('пропущені A', C.cex < .126), ('пропущені B', C.top1 > .344), ('з даними, не пропущені', have & ~((C.cex < .126) | (C.top1 > .344))), ('без даних', ~have)):
        g = C[m]; print('  %-24s сигналів %4d | на сигнал %+5.1f%% (до 01.11.2025: %+5.1f%%, після: %+5.1f%%) | стопів %2.0f%%, тейків %2.0f%%' % (lab, len(g), g.r.mean() * 100, g[g.t < S.T_L].r.mean() * 100, g[g.t >= S.T_L].r.mean() * 100, (g.r <= -.45).mean() * 100, (g.r >= .9).mean() * 100))
