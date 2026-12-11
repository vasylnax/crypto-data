"""L1H2 (HYPOTHESES.md 11.12.2026): вхід L1 лише коли OI/кап >= 0.40 тримається 48 із 72 год. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/l1h2_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np
import st_lib as S, l1a_run as A, dx_run as DX

if __name__ == '__main__':
    assert S.CG3
    H = A.load(); m = A.mask(H, om=0.4); names = S.all_names(); ci = H.ci.values; t = H.t.values
    hi = {c: np.sort(g.t.values[np.nan_to_num(g.om.values) >= 0.4]) for c, g in H.groupby('ci')}
    hold = np.array([(np.searchsorted(hi[c], x, 'left') - np.searchsorted(hi[c], x - 72, 'left')) if c in hi else 0 for c, x in zip(ci, t)])
    for lab, mm in (('A як зараз', m), ('B OI/кап тримається 48 із 72 год', m & (hold >= 48)), ('C тримається 24 із 72 год (довідково)', m & (hold >= 24))):
        E = A.ev_bot(H, mm); rows = []
        for c, g in E.groupby('ci'):
            df = S.load_st(names[c]); df = df.loc[:df.c.last_valid_index()]; h, l, cc = (df[x].values.astype(float) for x in ('h', 'l', 'c')); P = np.cumsum(np.nan_to_num(df.fr.values)); t0 = int(df.index[0])
            for x in g.t.values:
                i = int(x) - t0; r, j = DX.dyn(h, l, cc, P, i, 1, .30, 1.0, 720, 0, 0, 0, S.COST, S.SLIP, True)
                if np.isfinite(r):
                    rows.append((int(x), c, r, int(x) + (j - i if j > i else 720)))
        rows.sort(); op = []; take = []
        for x, c, r, e in rows:
            op = [(ee, cc_) for ee, cc_ in op if ee > x]
            if len(op) >= 8 or any(cc_ == c for ee, cc_ in op):
                continue
            op.append((e, c)); take.append((x, r))
        T = np.array(take); te = T[:, 0] >= S.T_L; r = T[:, 1]; allr = np.array([q[2] for q in rows]); allt = np.array([q[0] for q in rows]) >= S.T_L
        print('%-40s сигналів %3d / %3d, на угоду без обмеження місць %+6.2f / %+6.2f%% | з 8 місцями: угод %3d / %3d, на угоду %+6.2f / %+6.2f%%, $ %+7.0f / %+7.0f, без 3 найкращих %+5.2f%%, стопів %2.0f%%, тейків %2.0f%%' % (
            lab, (~allt).sum(), allt.sum(), allr[~allt].mean() * 100, allr[allt].mean() * 100, (~te).sum(), te.sum(), r[~te].mean() * 100, r[te].mean() * 100, r[~te].sum() * 750, r[te].sum() * 750, np.sort(r)[:-3].mean() * 100, (r <= -.29).mean() * 100, (r >= .95).mean() * 100))
