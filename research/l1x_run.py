"""L1X (HYPOTHESES.md 11.12.2026): продовження L1 після 30 діб, якщо сигнал ще діє. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/l1x_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, l1a_run as A

ST, TP, H0, MAXT = .30, 1.0, 720, 3


def leg(h, l, c, P, i, e, end):
    """Від години i (рівні стопа й тейка від ціни e) до end: (причина, індекс виходу, ціна виходу)."""
    for j in range(i + 1, end + 1):
        if l[j] > 0 and l[j] <= e * (1 - ST):
            return 'стоп', j, e * (1 - ST)
        if h[j] > 0 and h[j] >= e * (1 + TP):
            return 'тейк', j, e * (1 + TP)
    return 'час', end, c[end]


def main():
    H = A.load(); m = A.mask(H, om=0.4); E = A.ev_bot(H, m); names = S.all_names(); sig = {ci: set(g.t.values.tolist()) for ci, g in H[m].groupby('ci')}; rows = []
    for ci, g in E.groupby('ci'):
        df = S.load_st(names[ci]); df = df.loc[:df.c.last_valid_index()]; h, l, c = (df[x].values.astype(float) for x in ('h', 'l', 'c')); P = np.cumsum(np.nan_to_num(df.fr.values)); t0 = int(df.index[0]); n = len(c)
        for t in g.t.values:
            i = int(t) - t0
            if i + H0 * MAXT + 2 >= n or not (c[i] > 0):
                continue
            e = c[i]; why, j, px = leg(h, l, c, P, i, e, i + H0); fa = -(P[j] - P[i + 1]); rA = px / e - 1 - S.COST - (S.SLIP if why == 'стоп' else 0) + fa
            rec = dict(ci=ci, t=int(t), whyA=why, rA=rA, r30=px / e - 1, on=False, rB=rA, rC=rA, dB=(j - i) / 24, ext=np.nan, extd=0.0)
            if why == 'час':
                # B: тримати далі, поки сигнал діє в годину закінчення строку
                k = i + H0; whyB = 'час'; jB = k; pxB = c[k]; terms = 1; on = (int(t) + H0) in sig.get(ci, ()); rec['on'] = on
                while on and terms < MAXT:
                    whyB, jB, pxB = leg(h, l, c, P, k, e, k + H0); terms += 1
                    if whyB != 'час':
                        break
                    k = jB; on = (t0 + k) in sig.get(ci, ())
                if rec['on']:
                    rec['rB'] = pxB / e - 1 - S.COST - (S.SLIP if whyB == 'стоп' else 0) - (P[jB] - P[i + 1]); rec['dB'] = (jB - i) / 24
                    rec['ext'] = (pxB - c[i + H0]) / e - (S.SLIP if whyB == 'стоп' else 0) - (P[jB] - P[i + H0]); rec['extd'] = (jB - i - H0) / 24
                    # C: закрити й відкрити заново з новими рівнями
                    k = i + H0; tot = rA; terms = 1; on = True
                    while on and terms < MAXT:
                        e2 = c[k]; w2, j2, p2 = leg(h, l, c, P, k, e2, k + H0); tot += (p2 / e2 - 1 - S.COST - (S.SLIP if w2 == 'стоп' else 0) - (P[j2] - P[k + 1])) * (e2 / e) ** 0; terms += 1
                        if w2 != 'час':
                            break
                        k = j2; on = (t0 + k) in sig.get(ci, ())
                    rec['rC'] = tot
            rows.append(rec)
    R = pd.DataFrame(rows); R['te'] = R.t >= S.T_L; print('угод L1 (0.40) із запасом 90 діб даних: %d (навчання %d, останній рік %d); вихід A: %s' % (len(R), (~R.te).sum(), R.te.sum(), R.whyA.value_counts().to_dict()))
    T = R[R.whyA == 'час']; print('дожили до 30 діб: %d (%.0f%%); з них у мінусі на 30-й день %d, у плюсі %d; сигнал ще діє в %d (%.0f%%)' % (len(T), len(T) / len(R) * 100, (T.r30 < 0).sum(), (T.r30 >= 0).sum(), T.on.sum(), T.on.mean() * 100))
    fresh = R.rA.mean() / (R.dB[R.whyA != 'час'].sum() + 30 * (R.whyA == 'час').sum()) * len(R)
    for lab, q in (('усі продовжені', T[T.on]), ('  на 30-й день у мінусі', T[T.on & (T.r30 < 0)]), ('  на 30-й день у плюсі', T[T.on & (T.r30 >= 0)]), ('сигнал уже не діє (закрито, як зараз)', T[~T.on])):
        a = q[~q.te]; b = q[q.te]
        if lab.startswith('сигнал'):
            print('%-36s n %3d / %3d | результат за 30 діб %+6.2f / %+6.2f%% | що було б далі за 30 діб — не рахую (умова не діє)' % (lab, len(a), len(b), a.rA.mean() * 100, b.rA.mean() * 100)); continue
        d = q.rB - q.rA; w = pd.DataFrame({'v': d - d.mean(), 'g': q.t // 168}).groupby('g').v.sum().values; t = d.mean() / max(np.sqrt((w ** 2).sum()) / max(len(d), 1), 1e-12) if len(d) > 5 else np.nan
        print('%-36s n %3d / %3d | A (закрити) %+6.2f / %+6.2f%% | B (тримати) %+6.2f / %+6.2f%% | C (перезайти) %+6.2f / %+6.2f%% | саме продовження %+6.2f / %+6.2f%% за %.0f діб (на добу %+.3f / %+.3f%%) | t різниці B−A %+.1f | у продовженні: стопів %.0f%%, тейків %.0f%%' % (
            lab, len(a), len(b), a.rA.mean() * 100, b.rA.mean() * 100, a.rB.mean() * 100, b.rB.mean() * 100, a.rC.mean() * 100, b.rC.mean() * 100, a.ext.mean() * 100, b.ext.mean() * 100, q.extd.mean(),
            a.ext.sum() / max(a.extd.sum(), 1) * 100, b.ext.sum() / max(b.extd.sum(), 1) * 100, t, (q.rB - q.r30 < -.25).mean() * 100 if len(q) else 0, (q.rB > .95).mean() * 100 if len(q) else 0))
    print('для порівняння: нова угода L1 у середньому %+.2f%% за угоду, на добу в позиції %+.3f%%' % (R.rA.mean() * 100, fresh * 100))
    print('усі угоди разом: A %+.2f%% / %+.2f%% на угоду | B %+.2f%% / %+.2f%% | C %+.2f%% / %+.2f%%' % (R[~R.te].rA.mean() * 100, R[R.te].rA.mean() * 100, R[~R.te].rB.mean() * 100, R[R.te].rB.mean() * 100, R[~R.te].rC.mean() * 100, R[R.te].rC.mean() * 100))
    R.to_pickle('/tmp/ws3/l1x.pkl')


if __name__ == '__main__':
    assert S.CG3; main()
