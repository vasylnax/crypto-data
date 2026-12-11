"""L1X2 (HYPOTHESES.md 11.12.2026): продовження L1 ще на 30 діб — групи за OI/кап на 30-й день, вихід за рівнями або «в нуль». ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/l1x2_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, l1a_run as A

ST, TP, H0 = .30, 1.0, 720

if __name__ == '__main__':
    assert S.CG3
    H = A.load(); E = A.ev_bot(H, A.mask(H, om=0.4)); names = S.all_names(); omh = {ci: dict(zip(g.t.values.tolist(), g.om.values.tolist())) for ci, g in H.groupby('ci')}; rows = []
    for ci, g in E.groupby('ci'):
        df = S.load_st(names[ci]); df = df.loc[:df.c.last_valid_index()]; h, l, c = (df[x].values.astype(float) for x in ('h', 'l', 'c')); P = np.cumsum(np.nan_to_num(df.fr.values)); t0 = int(df.index[0]); n = len(c)
        for t in g.t.values:
            i = int(t) - t0
            if i + 2 * H0 + 2 >= n or not (c[i] > 0):
                continue
            e = c[i]; k = i + H0
            if (np.nanmin(l[i + 1:k + 1]) <= e * (1 - ST)) or (np.nanmax(h[i + 1:k + 1]) >= e * (1 + TP)) or not (c[k] > 0):
                continue
            r30 = c[k] / e - 1; om = omh.get(ci, {}).get(int(t) + H0); out = {}
            for var in ('B', 'D'):
                why, j, px = 'час', k + H0, c[k + H0]
                for q in range(k + 1, k + H0 + 1):
                    if l[q] > 0 and l[q] <= e * (1 - ST):
                        why, j, px = 'стоп', q, e * (1 - ST); break
                    if h[q] > 0 and h[q] >= e * (1 + TP):
                        why, j, px = 'тейк', q, e * (1 + TP); break
                    if var == 'D' and r30 < 0 and h[q] >= e:
                        why, j, px = 'нуль', q, e; break
                out[var] = ((px - c[k]) / e - (S.SLIP if why == 'стоп' else 0) - (P[j] - P[k]), why, (j - k) / 24)
            rows.append(dict(ci=ci, t=int(t), r30=r30, om=om, extB=out['B'][0], whyB=out['B'][1], dB=out['B'][2], extD=out['D'][0], whyD=out['D'][1], dD=out['D'][2]))
    R = pd.DataFrame(rows); R['te'] = R.t >= S.T_L; print('дожили до 30 діб із запасом ще 30 діб даних: %d (навчання %d, останній рік %d); на 30-й день у середньому %+.1f%%' % (len(R), (~R.te).sum(), R.te.sum(), R.r30.mean() * 100))

    def show(lab, q):
        a = q[~q.te]; b = q[q.te]
        if min(len(a), len(b)) < 5:
            print('%-44s мало (%d / %d)' % (lab, len(a), len(b))); return
        d = q.extB; w = pd.DataFrame({'v': d - d.mean(), 'g': q.t // 168}).groupby('g').v.sum().values; t = d.mean() / max(np.sqrt((w ** 2).sum()) / len(d), 1e-12); ok = min(len(a), len(b)) >= 30 and a.extB.mean() > 0 and b.extB.mean() > 0 and t >= 2
        print('%-44s n %2d / %2d | на 30-й день %+6.1f / %+6.1f%% | продовження B: %+6.2f / %+6.2f%% (t %+.1f; на добу %+.2f / %+.2f%%; стоп %2.0f%%, тейк %2.0f%%, плюсових %2.0f%%) | D «у нуль»: %+6.2f / %+6.2f%% (вихід у нуль %2.0f%%)%s' % (
            lab, len(a), len(b), a.r30.mean() * 100, b.r30.mean() * 100, a.extB.mean() * 100, b.extB.mean() * 100, t, a.extB.sum() / a.dB.sum() * 100, b.extB.sum() / b.dB.sum() * 100, (q.whyB == 'стоп').mean() * 100, (q.whyB == 'тейк').mean() * 100,
            (q.extB > 0).mean() * 100, a.extD.mean() * 100, b.extD.mean() * 100, (q.whyD == 'нуль').mean() * 100, '  ← ЗАРАХОВАНО' if ok else ''))

    hi = R.om >= 0.4
    for lab, q in (('(i) усі', R), ('   у мінусі на 30-й день', R[R.r30 < 0]), ('   у плюсі на 30-й день', R[R.r30 >= 0]), ('(ii) OI/кап ще >= 0.40', R[hi]), ('   у мінусі на 30-й день', R[hi & (R.r30 < 0)]), ('   у плюсі на 30-й день', R[hi & (R.r30 >= 0)]),
                   ('(iii) OI/кап < 0.40 або не в кандидатах', R[~hi]), ('   у мінусі на 30-й день', R[~hi & (R.r30 < 0)]), ('   у плюсі на 30-й день', R[~hi & (R.r30 >= 0)])):
        show(lab, q)
