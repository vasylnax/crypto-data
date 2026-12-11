"""AUD-5 (HYPOTHESES.md 11.12.2026): збірка портфеля — варіанти сум M0…M4 у рушії ROB (L1 і LF можуть разом), LF з фільтром розмивання.
ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/aud5_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, ws2_search as W, rob_run as RB

MIX = [('M0 як зараз', dict(v2=(1000, 8), L1=(750, 8), LF=(150, 6))), ('M1 = M0 + PS 6×300 + CR 4×300', dict(v2=(1000, 8), L1=(750, 8), LF=(150, 6), PS=(300, 6), CR=(300, 4))),
       ('M2 = M0, LF 12×150, + PS 6×300', dict(v2=(1000, 8), L1=(750, 8), LF=(150, 12), PS=(300, 6))), ('M3 рівний: v2 8×750, L1 8×750, LF 12×200, PS 6×300, CR 4×200', dict(v2=(750, 8), L1=(750, 8), LF=(200, 12), PS=(300, 6), CR=(200, 4))),
       ('M4 менше v2: v2 8×500, L1 8×750, LF 12×200, PS 8×300', dict(v2=(500, 8), L1=(750, 8), LF=(200, 12), PS=(300, 8)))]
D = lambda y, m: int(pd.Timestamp(y, m, 1).timestamp() // 3600); PER = [(D(2023, 11), D(2024, 11), 12), (D(2024, 11), D(2025, 11), 12), (D(2025, 11), D(2027, 1), 13.2)]


def ev(C, mix, detail=False):
    for k, (usd, slots) in mix.items():
        RB.CFG[k]['usd'] = usd; RB.CFG[k]['slots'] = slots
    use = [k for k in RB.PRIO if k in mix]; res = []
    for sd in range(5):
        T, _ = RB.run(C, use, ('L1', 'LF'), sd); T = T.copy(); T['usd'] = T.r * T.k.map(lambda k: RB.CFG[k]['usd']); T['mar'] = T.k.map(lambda k: RB.CFG[k]['usd'] / RB.CFG[k]['lev'])
        mon = T.groupby(pd.to_datetime(T.tx * 3600, unit='s').dt.to_period('M')).usd.sum(); mon = mon.reindex(pd.period_range(mon.index.min(), mon.index.max(), freq='M'), fill_value=0.0)
        eq = T.sort_values('tx').usd.cumsum().values; dd = (np.maximum.accumulate(eq) - eq).max(); e = pd.concat([pd.Series(T.mar.values, index=T.t.values), pd.Series(-T.mar.values, index=T.tx.values)]).sort_index(kind='stable').groupby(level=0).sum().cumsum()
        mh = e.reindex(np.arange(T.t.min(), T.tx.max() + 1)).ffill().fillna(0).values; yr = [T[(T.t >= a) & (T.t < b)].usd.sum() / n for a, b, n in PER]; lg = T[T.k.isin(['L1', 'LF'])].usd.sum()
        res.append([T.usd.sum(), *yr, (mon > 0).mean() * 100, mon.min(), dd, mh.max(), np.quantile(mh, .95), lg / T.usd.sum() * 100, min(yr) / dd] + [T[T.k == k].usd.sum() for k in RB.PRIO] + [len(T[T.k == k]) for k in RB.PRIO])
    return np.median(np.array(res), 0)


if __name__ == '__main__':
    assert S.CG3
    C = RB.cands().reset_index(drop=True); SUP = S.supply_hist(); dil = np.full(len(C), np.nan); d = (C.t.values // 24).astype(int)
    for s, ix in C[C.k == 'LF'].groupby('s').groups.items():
        sup = SUP.get(s)
        if sup is None or not len(sup):
            continue
        sv = sup.reindex(range(int(sup.index.min()), int(sup.index.max()) + 1)).ffill(limit=5); ix = np.asarray(ix); a = sv.reindex(d[ix] - 1).values; b = sv.reindex(d[ix] - 91).values; dil[ix] = np.where((a > 0) & (b > 0), a / b - 1, np.nan)
    drop = (C.k.values == 'LF') & (dil >= .109); print('LF: кандидатів-годин %d, відсіяно фільтром розмивання %d (%.0f%%)' % ((C.k == 'LF').sum(), drop.sum(), drop.sum() / max((C.k == 'LF').sum(), 1) * 100)); C0 = C[~drop].reset_index(drop=True)
    hdr = '%-58s %8s | %s | %5s %7s %7s | %6s %6s | %5s | %s' % ('варіант', 'разом $', '$/міс по роках (1 / 2 / 3)', 'плюс%', 'найгірш', 'просад', 'пік', '95%', 'лонг%', 'слабкий рік / просадка'); print(hdr)
    out = {}
    for lab, mix in MIX:
        m = ev(C0, mix); out[lab] = m; print('%-58s %+8.0f | %+6.0f / %+6.0f / %+6.0f | %4.0f%% %+7.0f %7.0f | %6.0f %6.0f | %4.0f%% | %.2f%s' % (lab, *m[:11], '' if m[7] <= 7000 else '   (пік застави > $7,000)'))
        print('      внесок $: ' + ' | '.join('%s %+.0f (%d угод)' % (k, m[11 + i], m[16 + i]) for i, k in enumerate(RB.PRIO) if k in mix))
    # розвідка: ті самі M1 і M3 з фільтрами з AUD-1 (CR: найбільший ріст 90 д >= 0.281; v2: без OI/кап >= 0.20)
    X, OL, OS, ci, t = W.load(); del OL, OS; names = np.array(S.all_names()); cm = {n: i for i, n in enumerate(names)}; a_ = np.searchsorted(ci, np.arange(len(names)), 'left'); b_ = np.searchsorted(ci, np.arange(len(names)), 'right')

    def row(c, tt):
        a, b = a_[c], b_[c]
        if a == b:
            return -1
        j = np.searchsorted(t[a:b], tt, 'right') - 1
        return a + j if j >= 0 and tt - t[a + j] <= 6 else -1

    sel = C0.k.isin(['CR', 'v2']).values; rw = np.full(len(C0), -1)
    rw[sel] = [row(cm[s], int(x)) if s in cm else -1 for s, x in zip(C0.s.values[sel], C0.t.values[sel])]
    mp = np.where(rw >= 0, X['maxpump90'][np.maximum(rw, 0)], np.nan); om = np.where(rw >= 0, X['om'][np.maximum(rw, 0)], np.nan); k = C0.k.values
    C1 = C0[~((k == 'CR') & ~(mp >= .281)) & ~((k == 'v2') & (om >= .20))].reset_index(drop=True)
    for lab, mix in (MIX[0], MIX[1], MIX[3]):
        m = ev(C1, mix); print('%-58s %+8.0f | %+6.0f / %+6.0f / %+6.0f | %4.0f%% %+7.0f %7.0f | %6.0f %6.0f | %4.0f%% | %.2f' % ('розвідка, з фільтрами CR і v2: ' + lab[:26], *m[:11]))
