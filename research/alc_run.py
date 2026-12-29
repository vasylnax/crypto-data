"""ALC26 (HYPOTHESES.md 29.12.2026): розподіл під рахунок ≈ $26,000. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/alc_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, rob_run as RB, ent_run as E

BASE = dict(L1=750, LF=150, PS=550, CR=500); NRUN = 15; KS = ('L1', 'LF', 'PS', 'CR')


def ev(C, mix):
    for k, (usd, slots) in mix.items():
        RB.CFG[k]['usd'] = usd; RB.CFG[k]['slots'] = slots
    use = [k for k in RB.PRIO if k in mix]; res = []
    for sd in range(NRUN):
        T, _ = RB.run(C.sample(frac=1, random_state=sd).reset_index(drop=True), use, ('L1', 'LF'), sd); T = T.copy()
        size = T.k.map(lambda k: RB.CFG[k]['usd']).values.astype(float); base = T.k.map(BASE).values; pen = .003 * np.maximum(size - base, 0) / base
        T['usd'] = (T.r.values - pen) * size; T['mar'] = size / T.k.map(lambda k: RB.CFG[k]['lev']).values
        mon = T.groupby(pd.to_datetime(T.tx * 3600, unit='s').dt.to_period('M')).usd.sum(); mon = mon.reindex(pd.period_range(mon.index.min(), mon.index.max(), freq='M'), fill_value=0.0)
        o = np.argsort(T.tx.values, kind='stable'); eq = T.usd.values[o].cumsum(); dd = (np.maximum.accumulate(eq) - eq).max(); trn = T.t.values < S.T_L
        et = T.usd.values[o][trn[o]].cumsum(); ddt = (np.maximum.accumulate(et) - et).max()
        e = pd.concat([pd.Series(T.mar.values, index=T.t.values), pd.Series(-T.mar.values, index=T.tx.values)]).sort_index(kind='stable').groupby(level=0).sum().cumsum()
        yr = [T[(T.t >= a) & (T.t < b)].usd.sum() / n for a, b, n in E.PER]
        res.append([T.usd.sum(), T.usd[trn].sum(), T.usd[~trn].sum(), *yr, mon.min(), dd, e.max(), ddt, (mon > 0).mean() * 100, len(T)] + [T[T.k == k].usd.sum() for k in KS] + [(T.k == k).sum() for k in KS])
    return np.median(np.array(res), 0)


def line(lab, mix, m):
    print('%s  [%s]\n      разом %+.0f$ (навчання %+.0f, останній рік %+.0f) | $/міс %+.0f / %+.0f / %+.0f | найгірший місяць %+.0f | просадка $%.0f (навч. $%.0f) | $/просадка %.1f | пік застави $%.0f | плюсових місяців %.0f%% | угод %d | внесок %s' % (
        lab, ', '.join('%s %d × %d' % (k, s, u) for k, (u, s) in mix.items()), m[0], m[1], m[2], m[3], m[4], m[5], m[6], m[7], m[9], m[0] / m[7], m[8], m[10], m[11],
        ', '.join('%s %+.0f (%d)' % (k, m[12 + i], m[16 + i]) for i, k in enumerate(KS) if k in mix)), flush=True)


def main():
    assert S.CG3
    C = E.prep()[['k', 's', 't', 'tx', 'r']].copy(); R = RB.cands(); CR = R[R.k == 'CR'][['k', 's', 't', 'tx', 'r']]; CA = pd.concat([C, CR], ignore_index=True)
    print('кандидатів:', {k: int((CA.k == k).sum()) for k in KS})
    RB.CFG['CR'].update(lev=1, side=1)
    V = {'V0 чинний набір ($12.9k)': dict(L1=(750, 8), LF=(150, 16), PS=(550, 10)),
         'V1 удвічі більша сума': dict(L1=(1500, 8), LF=(300, 16), PS=(1100, 10)),
         'V2 удвічі більше місць': dict(L1=(750, 16), LF=(150, 32), PS=(550, 20)),
         'V3 посередині': dict(L1=(1000, 12), LF=(200, 24), PS=(730, 15))}
    M = {}
    for lab, mix in V.items():
        M[lab] = ev(C, mix); line(lab, mix, M[lab])
    c3 = [l for l in V if not l.startswith('V0')]; mind = min(M[l][9] for l in c3); okk = [l for l in c3 if M[l][9] <= mind * 1.1]; best = max(okk, key=lambda l: M[l][1])
    v1 = 'V1 удвічі більша сума'
    if best != v1 and M[best][1] < M[v1][1] * 1.05 and M[v1][9] <= mind * 1.1:
        print('\nнайкращий на навчанні %s, але різниця з V1 < 5%% → беру V1' % best); best = v1
    print('\nОБРАНО серед V1–V3: %s' % best); bm = V[best]
    for k in ('L1', 'LF', 'PS'):
        mix = {x: v for x, v in bm.items() if x != k}; line('   без %s' % k, mix, ev(C, mix))
    X = {'V5 CR замість LF': dict(L1=(1500, 8), PS=(1100, 10), CR=(600, 8)), 'V6 усі чотири': dict(L1=(1500, 8), PS=(900, 10), LF=(200, 16), CR=(600, 6))}
    for lab, mix in X.items():
        m = ev(CA, mix); b = M[best]; ok = m[1] >= b[1] * 1.05 and m[2] >= b[2] * 1.05 and m[0] / m[7] >= b[0] / b[7]
        line(lab, mix, m); print('      → %s' % ('КРАЩИЙ за обраний (за записом)' if ok else 'не кращий за обраний'))


if __name__ == '__main__':
    main()
