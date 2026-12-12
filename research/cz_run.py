"""CZ2 (HYPOTHESES.md 12.12.2026): правило ТО (лонг: OI Binance <= $4.75 млн і сумарний OI всіх бірж / кап >= 0.1879; стоп 50 / тейк 200 / 30 діб) з місцями й перетин із LF, L1.
ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/cz_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, ws2_search as W, rob_run as RB, dx_run as DX

INF = np.inf


def cands():
    fn = '/tmp/ws3/to_c.pkl'
    if os.path.exists(fn):
        return pd.read_pickle(fn)
    X, OL, OS, ci, t = W.load(); full = np.isfinite(OL).all(1) & np.isfinite(OS).all(1); del OL, OS; Z = np.load('/tmp/ws3/cz.npz'); names = np.array(S.all_names()); nn = lambda k, d: np.nan_to_num(X[k], nan=d)
    m = full & (nn('loi', INF) <= 6.677) & (np.nan_to_num(Z['tot_om'], nan=-INF) >= .1879); idx = np.flatnonzero(m)
    lf = (nn('loi', INF) <= 6.5383) & (nn('lcap', INF) <= 8.01) & (nn('fsum168', -INF) >= .287); l1 = nn('om', -INF) >= .4; yr = np.where(t[idx] < S.T_Y2, 0, np.where(t[idx] < S.T_L, 1, 2))
    print('рядків ТО %d на %d монетах; збіг з умовами LF %.0f%%, з OI/кап Binance >= 0.40 %.0f%%; за роками рядків %s' % (len(idx), len(set(ci[idx])), lf[idx].mean() * 100, l1[idx].mean() * 100, [int((yr == k).sum()) for k in range(3)]))
    tl = X['tail'][idx] > 0; rows = []
    for c_ in np.unique(ci[idx]):
        t0, (h, l, c), P = DX.paths(int(c_))
        for k in np.flatnonzero(ci[idx] == c_):
            r, jx = DX.dyn(h, l, c, P, int(t[idx[k]]) - t0, 1, .5, 2.0, 720, 0, 0, 0, S.COST, S.SLIP, bool(tl[k]))
            if jx >= 0 and np.isfinite(r):
                rows.append(('TO', names[c_], int(t[idx[k]]), int(jx + t0), r))
    C = pd.DataFrame(rows, columns=['k', 's', 't', 'tx', 'r']); C.to_pickle(fn); return C


def show(lab, C, use, cfg):
    old = {k: dict(v) for k, v in RB.CFG.items()}; RB.CFG.update({k: dict(RB.CFG.get(k, {}), **v) for k, v in cfg.items()}); res = []
    for sd in range(5):
        T, _ = RB.run(C, use, (), sd); u = T.k.map(lambda k: RB.CFG[k]['usd']).values; pnl = T.r.values * u; y = np.where(T.t.values < S.T_Y2, 0, np.where(T.t.values < S.T_L, 1, 2)); o = np.argsort(T.tx.values); eq = np.cumsum(pnl[o])
        mon = pd.Series(pnl[o], index=pd.to_datetime(T.tx.values[o] * 3600, unit='s')).resample('ME').sum()
        res.append([(y == k).sum() for k in range(3)] + [pnl[y == k].sum() for k in range(3)] + [mon.min(), (np.maximum.accumulate(eq) - eq).max(), (mon > 0).mean() * 100, T.r.mean() * 100, (T.r <= -.45).mean() * 100, (T.r >= .9).mean() * 100])
    m = np.median(np.array(res, float), 0); print('%-22s угод %3.0f / %3.0f / %3.0f | $ %+6.0f / %+6.0f / %+6.0f | найгірший місяць %+5.0f | просадка $%4.0f | плюсових місяців %2.0f%% | на угоду %+5.1f%%, стопів %2.0f%%, великих тейків %2.0f%%' % (lab, *m), flush=True)
    RB.CFG.clear(); RB.CFG.update(old)


if __name__ == '__main__':
    assert S.CG3
    C = pd.concat([RB.cands(), cands()], ignore_index=True); RB.CFG['TO'] = dict(RB.CFG['LF'], usd=150, slots=6); RB.PRIO.append('TO') if 'TO' not in RB.PRIO else None; print('LF у роботі:', RB.CFG['LF'])
    show('LF: 6 місць', C, ['LF'], {}); show('ТО: 6 × $150', C, ['TO'], {}); show('ТО: 12 × $150', C, ['TO'], {'TO': dict(slots=12)}); show('LF 6 + ТО 6', C, ['LF', 'TO'], {})
