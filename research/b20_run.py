"""B20 (HYPOTHESES.md 11.12.2026): розподіл під бюджет $20,000 — варіанти B0…B5 у рушії ROB. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/b20_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, rob_run as RB

MIX = [('B0 як зараз', dict(v2=(1000, 8), L1=(750, 8), LF=(150, 6))), ('B1 усе вдвічі', dict(v2=(2000, 8), L1=(1500, 8), LF=(300, 6))),
       ('B2 більше місць: L1 16×750, LF 12×300, PS 6×300', dict(v2=(1000, 8), L1=(750, 16), LF=(300, 12), PS=(300, 6))), ('B3 L1 12×1000, LF 12×200, PS 8×300', dict(v2=(1000, 8), L1=(1000, 12), LF=(200, 12), PS=(300, 8))),
       ('B4 L1 8×1500, LF 12×200, PS 6×300, CR 4×300', dict(v2=(1000, 8), L1=(1500, 8), LF=(200, 12), PS=(300, 6), CR=(300, 4))), ('B5 обережний: L1 12×750, LF 12×200, PS 6×300', dict(v2=(1000, 8), L1=(750, 12), LF=(200, 12), PS=(300, 6)))]
D = lambda y, m: int(pd.Timestamp(y, m, 1).timestamp() // 3600); PER = [(D(2023, 11), D(2024, 11), 12), (D(2024, 11), D(2025, 11), 12), (D(2025, 11), D(2027, 1), 13.2)]
STOP = dict(v2=.08, L1=.30, LF=.50, PS=.50, CR=.50)


def ev(C, mix):
    for k, (usd, slots) in mix.items():
        RB.CFG[k]['usd'] = usd; RB.CFG[k]['slots'] = slots
    pen = dict(v2=.001 * max(mix.get('v2', (1000,))[0] - 1000, 0) / 1000, L1=.003 * max(mix.get('L1', (750,))[0] - 750, 0) / 750); use = [k for k in RB.PRIO if k in mix]; res = []
    for sd in range(5):
        T, _ = RB.run(C, use, ('L1', 'LF'), sd); T = T.copy(); T['usd'] = (T.r - T.k.map(lambda k: pen.get(k, 0.0))) * T.k.map(lambda k: RB.CFG[k]['usd']); T['mar'] = T.k.map(lambda k: RB.CFG[k]['usd'] / RB.CFG[k]['lev'])
        mon = T.groupby(pd.to_datetime(T.tx * 3600, unit='s').dt.to_period('M')).usd.sum(); mon = mon.reindex(pd.period_range(mon.index.min(), mon.index.max(), freq='M'), fill_value=0.0)
        eq = T.sort_values('tx').usd.cumsum().values; dd = (np.maximum.accumulate(eq) - eq).max(); e = pd.concat([pd.Series(T.mar.values, index=T.t.values), pd.Series(-T.mar.values, index=T.tx.values)]).sort_index(kind='stable').groupby(level=0).sum().cumsum()
        mh = e.reindex(np.arange(T.t.min(), T.tx.max() + 1)).ffill().fillna(0).values; yr = [T[(T.t >= a) & (T.t < b)].usd.sum() / n for a, b, n in PER]; lg = T[T.k.isin(['L1', 'LF'])].usd.sum()
        res.append([T.usd.sum(), *yr, (mon > 0).mean() * 100, mon.min(), dd, mh.max(), np.median(mh), lg / T.usd.sum() * 100, min(yr) / dd, np.sort(mon.values)[:3].mean()] + [T[T.k == k].usd.sum() for k in RB.PRIO] + [len(T[T.k == k]) for k in RB.PRIO])
    return np.median(np.array(res), 0)


if __name__ == '__main__':
    assert S.CG3
    C = RB.cands().reset_index(drop=True); SUP = S.supply_hist(); dil = np.full(len(C), np.nan); d = (C.t.values // 24).astype(int)
    for s, ix in C[C.k == 'LF'].groupby('s').groups.items():
        sup = SUP.get(s)
        if sup is None or not len(sup):
            continue
        sv = sup.reindex(range(int(sup.index.min()), int(sup.index.max()) + 1)).ffill(limit=5); ix = np.asarray(ix); a = sv.reindex(d[ix] - 1).values; b = sv.reindex(d[ix] - 91).values; dil[ix] = np.where((a > 0) & (b > 0), a / b - 1, np.nan)
    C = C[~((C.k.values == 'LF') & (dil >= .109))].reset_index(drop=True)
    print('%-50s %8s | %-22s | %5s %7s %7s | %6s %6s | %5s | %5s | %s' % ('варіант', 'разом $', '$/міс: рік 1 / 2 / 3', 'плюс%', 'найгірш', 'просад', 'пік', 'медіан', 'лонг%', 'відн.', 'усі стопи разом: лонги / шорти'))
    for lab, mix in MIX:
        m = ev(C, mix); wl = sum(mix[k][0] * mix[k][1] * STOP[k] for k in ('L1', 'LF') if k in mix); ws = sum(mix[k][0] * mix[k][1] * STOP[k] for k in ('v2', 'PS', 'CR') if k in mix); full = sum(mix[k][0] * mix[k][1] / RB.CFG[k]['lev'] for k in mix)
        print('%-50s %+8.0f | %+6.0f / %+6.0f / %+6.0f | %4.0f%% %+7.0f %7.0f | %6.0f %6.0f | %4.0f%% | %5.2f | −$%.0f / −$%.0f%s' % (lab, *m[:11], wl, ws, '' if m[7] <= 14000 else '  (застава > $14,000)'))
        print('      внесок: ' + ' | '.join('%s %+.0f$ (%d угод, %+.1f%%)' % (k, m[12 + i], m[17 + i], m[12 + i] / max(m[17 + i], 1) / mix[k][0] * 100) for i, k in enumerate(RB.PRIO) if k in mix) + ' | повна застава $%.0f | три найгірші місяці в середньому %+.0f$' % (full, m[11]))
    print('\nL1 окремо, $750 на угоду, за кількістю місць:')
    for sl in (8, 12, 16, 24):
        m = ev(C, dict(L1=(750, sl))); print('   %2d місць: угод %3.0f, на угоду %+5.1f%%, $/міс по роках %+5.0f / %+5.0f / %+5.0f, просадка $%.0f, пік застави $%.0f' % (sl, m[17], m[12] / m[17] / 750 * 100, m[1], m[2], m[3], m[6], m[7]))
    print('LF окремо, $200 на угоду, за кількістю місць:')
    for sl in (6, 12, 18, 24):
        m = ev(C, dict(LF=(200, sl))); print('   %2d місць: угод %3.0f, на угоду %+5.1f%%, $/міс по роках %+5.0f / %+5.0f / %+5.0f, просадка $%.0f' % (sl, m[19], m[14] / m[19] / 200 * 100, m[1], m[2], m[3], m[6]))
    print('PS окремо, $300 на угоду:')
    for sl in (6, 8, 12):
        m = ev(C, dict(PS=(300, sl))); print('   %2d місць: угод %3.0f, на угоду %+5.1f%%, $/міс по роках %+5.0f / %+5.0f / %+5.0f, просадка $%.0f' % (sl, m[20], m[15] / m[20] / 300 * 100, m[1], m[2], m[3], m[6]))
