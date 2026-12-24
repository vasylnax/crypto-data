"""B13 (HYPOTHESES.md 18.12.2026 10:50): розподіл під рахунок $12,900 — варіанти C0…C8 у рушії ROB (той самий розрахунок, що B20).
ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/b13_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np
import st_lib as S, rob_run as RB, b20_run as B

BUD = 12900; MAR = .70 * BUD; LNG = .25 * BUD; STOP = dict(v2=.08, L1=.34, LF=.50, PS=.50, CR=.50)
MIX1 = [('C0 як зараз', dict(v2=(1000, 8), L1=(750, 8), LF=(150, 12))), ('C1 LF 18×150', dict(v2=(1000, 8), L1=(750, 8), LF=(150, 18))), ('C2 LF 12×250', dict(v2=(1000, 8), L1=(750, 8), LF=(250, 12))),
       ('C3 LF 16×200', dict(v2=(1000, 8), L1=(750, 8), LF=(200, 16))), ('C4 L1 8×1000', dict(v2=(1000, 8), L1=(1000, 8), LF=(150, 12))), ('C5 усе +20%', dict(v2=(1200, 8), L1=(900, 8), LF=(180, 12))),
       ('C6 як зараз + PS 5×300', dict(v2=(1000, 8), L1=(750, 8), LF=(150, 12), PS=(300, 5))), ('C7 v2 6×1000 + PS 7×300', dict(v2=(1000, 6), L1=(750, 8), LF=(150, 12), PS=(300, 7))),
       ('C8 LF 16×150 + PS 4×300', dict(v2=(1000, 8), L1=(750, 8), LF=(150, 16), PS=(300, 4)))]

MIX2 = [('E1 PS 5×300', dict(v2=(1000, 8), L1=(750, 8), LF=(150, 12), PS=(300, 5))), ('E2 PS 5×300 + LF 16×150', dict(v2=(1000, 8), L1=(750, 8), LF=(150, 16), PS=(300, 5))),
        ('E3 PS 7×300 + LF 16×150', dict(v2=(1000, 8), L1=(750, 8), LF=(150, 16), PS=(300, 7))), ('E4 PS 8×300', dict(v2=(1000, 8), L1=(750, 8), LF=(150, 12), PS=(300, 8))),
        ('E5 PS 8×300 + LF 18×150', dict(v2=(1000, 8), L1=(750, 8), LF=(150, 18), PS=(300, 8))), ('E6 PS 6×300 + LF 16×180 + L1 8×900', dict(v2=(1000, 8), L1=(900, 8), LF=(180, 16), PS=(300, 6))),
        ('E7 PS 5×300 + v2 8×1500', dict(v2=(1500, 8), L1=(750, 8), LF=(150, 12), PS=(300, 5))), ('E8 PS 8×300 + CR 4×300', dict(v2=(1000, 8), L1=(750, 8), LF=(150, 12), PS=(300, 8), CR=(300, 4))),
        ('E9 PS 10×300 + LF 16×150', dict(v2=(1000, 8), L1=(750, 8), LF=(150, 16), PS=(300, 10)))]
MIX3 = [('F%d LF 16×%d (E9 інше)' % (i, u), dict(v2=(1000, 8), L1=(750, 8), LF=(u, 16), PS=(300, 10))) for i, u in enumerate((150, 200, 250, 300))]
MIX4 = [('G0 як зараз (E9)', dict(v2=(1000, 8), L1=(750, 8), LF=(150, 16), PS=(300, 10))), ('G1 без v2, PS 10×300', dict(L1=(750, 8), LF=(150, 16), PS=(300, 10))),
        ('G2 без v2, PS 10×550', dict(L1=(750, 8), LF=(150, 16), PS=(550, 10))), ('G3 без v2, PS 16×350', dict(L1=(750, 8), LF=(150, 16), PS=(350, 16))),
        ('G4 v2 8×500 + PS 10×430', dict(v2=(500, 8), L1=(750, 8), LF=(150, 16), PS=(430, 10))), ('G5 без v2, PS 10×300 + CR 6×300', dict(L1=(750, 8), LF=(150, 16), PS=(300, 10), CR=(300, 6))),
        ('G6 без v2, PS 10×450 + CR 4×300', dict(L1=(750, 8), LF=(150, 16), PS=(450, 10), CR=(300, 4)))]
MIX5 = [('H0 новий набір (G2)', dict(L1=(750, 8), LF=(150, 16), PS=(550, 10))), ('H1 без LF', dict(L1=(750, 8), PS=(550, 10))), ('H2 без LF, PS 10×790', dict(L1=(750, 8), PS=(790, 10))),
        ('H3 без LF, L1 8×1050, PS 10×670', dict(L1=(1050, 8), PS=(670, 10))), ('H4 L1 8×900, PS 10×490', dict(L1=(900, 8), LF=(150, 16), PS=(490, 10))),
        ('H5 LF 16×100, PS 10×630', dict(L1=(750, 8), LF=(100, 16), PS=(630, 10))), ('H6 PS 14×400', dict(L1=(750, 8), LF=(150, 16), PS=(400, 14))),
        ('H7 без PS, v2 8×1000', dict(v2=(1000, 8), L1=(750, 8), LF=(150, 16))), ('H8 L1 + PS + CR 6×300', dict(L1=(750, 8), PS=(550, 10), CR=(300, 6))),
        ('H9 L1 8×1000, PS 10×430', dict(L1=(1000, 8), LF=(150, 16), PS=(430, 10)))]
MIX = {'2': MIX2, '3': MIX3, '4': MIX4, '5': MIX5}.get(os.environ.get('B13_ROUND'), MIX1)

if __name__ == '__main__':
    assert S.CG3
    C = RB.cands().reset_index(drop=True); SUP = S.supply_hist(); dil = np.full(len(C), np.nan); d = (C.t.values // 24).astype(int)
    for s, ix in C[C.k == 'LF'].groupby('s').groups.items():
        sup = SUP.get(s)
        if sup is None or not len(sup):
            continue
        sv = sup.reindex(range(int(sup.index.min()), int(sup.index.max()) + 1)).ffill(limit=5); ix = np.asarray(ix); a = sv.reindex(d[ix] - 1).values; b = sv.reindex(d[ix] - 91).values; dil[ix] = np.where((a > 0) & (b > 0), a / b - 1, np.nan)
    C = C[~((C.k.values == 'LF') & (dil >= .109))].reset_index(drop=True); best = None
    print('рахунок $%d: пікова застава <= $%.0f, усі лонги стопом <= $%.0f' % (BUD, MAR, LNG))
    for lab, mix in MIX:
        m = B.ev(C, mix); wl = sum(mix[k][0] * mix[k][1] * STOP[k] for k in ('L1', 'LF') if k in mix); ws = sum(mix[k][0] * mix[k][1] * STOP[k] for k in ('v2', 'PS', 'CR') if k in mix); full = sum(mix[k][0] * mix[k][1] / RB.CFG[k]['lev'] for k in mix)
        ok = full <= MAR and wl <= LNG
        print('%-26s разом %+7.0f | $/міс %+5.0f / %+5.0f / %+5.0f | плюсових %3.0f%% | найгірший %+6.0f | просадка $%5.0f | застава: повна $%5.0f, пік $%5.0f, медіана $%5.0f | відн. %.2f | усі стопи: лонги −$%.0f, шорти −$%.0f | %s' % (
            lab, m[0], m[1], m[2], m[3], m[4], m[5], m[6], full, m[7], m[8], m[10], wl, ws, ('вкладається' if ok else 'НЕ вкладається') + ' | застава %.0f%% рахунку, лонги стопом %.0f%%, шорти %.0f%%' % (full / BUD * 100, wl / BUD * 100, ws / BUD * 100)))
        print('      внесок: ' + ' | '.join('%s %+.0f$ (%d угод, %+.1f%%)' % (k, m[12 + i], m[17 + i], m[12 + i] / max(m[17 + i], 1) / mix[k][0] * 100) for i, k in enumerate(RB.PRIO) if k in mix) + ' | три найгірші місяці в середньому %+.0f$' % m[11])
        if ok and (best is None or m[10] > best[1]):
            best = (lab, m[10])
    print('найкращий за правилом вибору:', best)
