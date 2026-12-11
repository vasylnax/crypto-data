"""NB (HYPOTHESES.md 11.12.2026): ринково-нейтральний тижневий кошик за ознакою. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/nb_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np
import st_lib as S, ws2_search as W

FE = ('om', 'lcap', 'r168', 'r720', 'fsum168', 'oi168', 'vol168', 'crowd')

if __name__ == '__main__':
    assert S.CG3
    X, OL, OS, ci, t = W.load(); eL = S.exit_index(1, .5, 1e9, 168); eS = S.exit_index(-1, .5, 1e9, 168); rl = OL[:, eL]; rs = OS[:, eS]; del OL, OS
    wk = (t - 96) % 168 == 0                                              # понеділок 00:00 UTC (епоха — четвер)
    ok = wk & np.isfinite(rl) & np.isfinite(rs); weeks = np.unique(t[ok]); print('тижнів %d, монет на тиждень у середньому %.0f; ринок за тиждень: лонг усіх %+.2f%%, шорт усіх %+.2f%%' % (len(weeks), ok.sum() / len(weeks), rl[ok].mean() * 100, rs[ok].mean() * 100))
    hits = []
    for f in FE:
        x = X[f]; res = []
        for w in weeks:
            m = ok & (t == w) & np.isfinite(x); n = m.sum()
            if n < 100:
                continue
            idx = np.flatnonzero(m); o = idx[np.argsort(x[idx], kind='stable')]; k = n // 5
            lo, hi = o[:k], o[-k:]
            res.append((w, (rl[hi].mean() + rs[lo].mean()) / 2, (rl[lo].mean() + rs[hi].mean()) / 2, rl[hi].mean(), rs[lo].mean(), rl[lo].mean(), rs[hi].mean()))
        R = np.array(res); te = R[:, 0] >= S.T_L; a_hi = R[~te, 1].mean(); col = 1 if a_hi >= R[~te, 2].mean() else 2; v = R[:, col]; tt = v.mean() / (v.std(ddof=1) / np.sqrt(len(v)))
        hit = bool(v[~te].mean() >= .005 and v[te].mean() >= .005 and tt >= 3); cum = np.cumsum(v); dd = (np.maximum.accumulate(cum) - cum).max()
        print('%-34s %s | тиждень %+5.2f%% / %+5.2f%% (t %+.1f) | плюсових тижнів %2.0f%% / %2.0f%% | найгірший тиждень %+5.1f%%, просадка %4.1f%% | лонг-нога %+5.2f / %+5.2f%%, шорт-нога %+5.2f / %+5.2f%%%s' % (
            S.FN[f][:34], 'лонг ВИСОКЕ, шорт низьке' if col == 1 else 'лонг НИЗЬКЕ, шорт високе', v[~te].mean() * 100, v[te].mean() * 100, tt, (v[~te] > 0).mean() * 100, (v[te] > 0).mean() * 100, v.min() * 100, dd * 100,
            R[~te, 3 if col == 1 else 5].mean() * 100, R[te, 3 if col == 1 else 5].mean() * 100, R[~te, 4 if col == 1 else 6].mean() * 100, R[te, 4 if col == 1 else 6].mean() * 100, '  ← ЗАРАХОВАНО' if hit else ''))
        if hit:
            hits.append(f)
    print('\nЗараховано:', hits or 'нічого')
