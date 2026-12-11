"""AUD-3 (HYPOTHESES.md 11.12.2026): сигнали під час угоди для L1 і CR — у точці «мінус на половину стопа» тримати чи закрити.
ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/aud3_run.py"""
import os, sys, pickle, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S

FNM = dict(hrs='годин від входу', doi='зміна OI від входу', crowd='натовп зараз', dcrowd='зміна натовпу від входу', dtop='зміна топ-трейдерів від входу', fsum='сума фандингу від входу, %', f24='фандинг за останню добу, %',
           snet24='потік тейкерів спот за добу', fnet24='потік тейкерів фʼючерс за добу', vrel='обсяг за добу / доба перед входом', dbest='відстань від найкращої ціни після входу')


def tclu(v, t):
    if len(v) < 5:
        return np.nan
    q = pd.DataFrame({'v': v - v.mean(), 'g': t // 168}).groupby('g').v.sum().values
    return v.mean() / max(np.sqrt((q ** 2).sum()) / len(v), 1e-12)


def main():
    P = pickle.load(open('/tmp/ws3/aud1.pkl', 'rb'))['R']; names = S.all_names()
    for lab, key, side, st, tp, hold, trig in (('L1 лонг (0.40): точка −15%', 'L1 лонг (0.40)', 1, .30, 1.0, 720, .15), ('CR шорт: точка +25% проти нас', 'CR шорт', -1, .50, .50, 720, .25)):
        d = P[key]; rows = []; nall = 0
        for c in np.unique(d['c']):
            df = S.load_st(names[c]); df = df.loc[:df.c.last_valid_index()]; h, l, cl, qv, fnet, oi, crowd, top, sqv, snet = (df[x].values.astype(float) for x in ('h', 'l', 'c', 'qv', 'fnet', 'oi', 'crowd', 'toppos', 'sqv', 'snet'))
            fr = np.nan_to_num(df.fr.values.astype(float)); Pc = np.r_[0, np.cumsum(fr)]; t0 = int(df.index[0]); n = len(cl); cq = np.r_[0, np.cumsum(np.nan_to_num(qv))]; cf = np.r_[0, np.cumsum(np.nan_to_num(fnet))]; csq = np.r_[0, np.cumsum(np.nan_to_num(sqv))]; csn = np.r_[0, np.cumsum(np.nan_to_num(snet))]
            for tt in d['t'][d['c'] == c]:
                i = int(tt) - t0
                if i < 48 or i + 2 >= n or not (cl[i] > 0):
                    continue
                nall += 1; e = cl[i]; end = min(i + hold, n - 1); q0 = None; why = 'час'; j = end
                for q in range(i + 1, end + 1):
                    adv = (l[q] <= e * (1 - st)) if side > 0 else (h[q] >= e * (1 + st)); fav = (h[q] >= e * (1 + tp)) if side > 0 else (l[q] <= e * (1 - tp))
                    if adv:
                        why = 'стоп'; j = q; break
                    if fav:
                        why = 'тейк'; j = q; break
                    if q0 is None and ((cl[q] <= e * (1 - trig)) if side > 0 else (cl[q] >= e * (1 + trig))):
                        q0 = q
                if q0 is None:
                    continue
                fund = lambda a, b: side * (Pc[b + 1] - Pc[a + 1])
                rf = (-st - S.SLIP if why == 'стоп' else tp if why == 'тейк' else side * (cl[j] / e - 1)) - S.COST - fund(i, j); rx = side * (cl[q0] / e - 1) - S.COST - fund(i, q0); q = q0
                s24 = csq[q + 1] - csq[q - 23]; v24 = cq[q + 1] - cq[q - 23]; v0 = cq[i + 1] - cq[i - 23]
                rows.append(dict(t=int(tt), H=rf - rx, rf=rf, rx=rx, why=why, hrs=q - i, doi=oi[q] / oi[i] - 1 if oi[i] > 0 and oi[q] > 0 else np.nan, crowd=crowd[q], dcrowd=crowd[q] - crowd[i], dtop=top[q] - top[i],
                                 fsum=(Pc[q + 1] - Pc[i + 1]) * 100, f24=(Pc[q + 1] - Pc[q - 23]) * 100, snet24=(csn[q + 1] - csn[q - 23]) / s24 if s24 > 0 else np.nan, fnet24=(cf[q + 1] - cf[q - 23]) / v24 if v24 > 0 else np.nan,
                                 vrel=v24 / v0 if v0 > 0 else np.nan, dbest=(cl[q] / np.nanmax(h[i:q + 1]) - 1) if side > 0 else (cl[q] / np.nanmin(l[i:q + 1]) - 1)))
        D = pd.DataFrame(rows); split = int(D.t.median()) if key.startswith('L1') else S.T_L; disc = (D.t < split).values; conf = ~disc; H = D.H.values; tt = D.t.values
        print('\n=== %s: угод %d, до точки дійшли %d (%.0f%%): розкриття %d, підтвердження %d. Далі: стоп %.0f%%, тейк %.0f%%, за часом %.0f%%' % (lab, nall, len(D), len(D) / nall * 100, disc.sum(), conf.sum(), (D.why == 'стоп').mean() * 100, (D.why == 'тейк').mean() * 100, (D.why == 'час').mean() * 100))
        print('   усі в точці: «тримати» мінус «закрити зараз» = %+.2f пп (t %+.1f) / %+.2f пп (t %+.1f); тримати дає %+.1f / %+.1f%%, закрити зараз %+.1f / %+.1f%%' % (
            H[disc].mean() * 100, tclu(H[disc], tt[disc]), H[conf].mean() * 100, tclu(H[conf], tt[conf]), D.rf[disc].mean() * 100, D.rf[conf].mean() * 100, D.rx[disc].mean() * 100, D.rx[conf].mean() * 100))
        res = []
        for f in FNM:
            x = D[f].values.astype(float); ok = np.isfinite(x)
            if (ok & disc).sum() < 75 or (ok & conf).sum() < 45:
                continue
            q1, q2 = np.quantile(x[ok & disc], [1 / 3, 2 / 3])
            for nm, m in (('низ', ok & (x <= q1)), ('верх', ok & (x >= q2))):
                a = m & disc; b = m & conf
                if a.sum() < 25 or b.sum() < 15:
                    continue
                ta = tclu(H[a], tt[a]); tb = tclu(H[b], tt[b]); sel = H[a].mean() <= -.04 and ta <= -2; ok2 = sel and H[b].mean() < 0 and tb <= -1.7
                res.append((H[a].mean(), f, nm, q1 if nm == 'низ' else q2, a.sum(), b.sum(), H[b].mean(), ta, tb, sel, ok2, (D.why[a] == 'стоп').mean(), (D.why[b] == 'стоп').mean()))
        res.sort(); S_ = [x for x in res if x[9]]; print('   третин перевірено %d, відбір пройшли %d, підтверджено %d' % (len(res), len(S_), sum(x[10] for x in S_)))
        for x in (S_ if S_ else res[:3]):
            print('     %s %-40s %s (%s %.3g): тримати − закрити %+6.2f пп (t %+.1f, n %d) / %+6.2f пп (t %+.1f, n %d) | далі стоп у %.0f%% / %.0f%%%s' % (
                '•' if x[9] else '·', FNM[x[1]], x[2], '<=' if x[2] == 'низ' else '>=', x[3], x[0] * 100, x[7], x[4], x[6] * 100, x[8], x[5], x[11] * 100, x[12] * 100, '  ← ПІДТВЕРДЖЕНО' if x[10] else ('' if x[9] else '  (найближче)')))
        best = sorted(res, key=lambda x: -x[0])[:2]
        for x in best:
            print('     + де тримати найвигідніше: %-34s %s: %+6.2f пп / %+6.2f пп (n %d / %d)' % (FNM[x[1]], x[2], x[0] * 100, x[6] * 100, x[4], x[5]))


if __name__ == '__main__':
    assert S.CG3; main()
