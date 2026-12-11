"""TM (HYPOTHESES.md 11.12.2026): час входу — година доби (блоки по 4 год UTC) і вихідні для п'яти правил. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/tm_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np
import st_lib as S, cgx_run as G

if __name__ == '__main__':
    assert S.CG3
    TR = G.trades(); hits = []; n = 0
    for lab, T in TR.items():
        T = T.reset_index(drop=True); r = T.r.values; t = T.t.values.astype(np.int64); te = t >= S.T_L; hr = t % 24; wd = (t // 24 + 3) % 7      # 0 = понеділок
        print('\n%s: %d угод (навчання %d, останній рік %d), у середньому %+.2f%% / %+.2f%%' % (lab, len(T), (~te).sum(), te.sum(), r[~te].mean() * 100, r[te].mean() * 100))
        groups = [('%02d–%02d UTC (%02d–%02d Київ)' % (a, a + 4, (a + 2) % 24, (a + 6) % 24), (hr >= a) & (hr < a + 4)) for a in range(0, 24, 4)] + [('вихідні (сб–нд)', wd >= 5)]
        for nm, m in groups:
            n += 1; a = ~m; na, nb = (m & ~te).sum(), (m & te).sum()
            if min(na, nb) < 40:
                print('   %-28s мало угод (%d / %d)' % (nm, na, nb)); continue
            d1 = (r[m & ~te].mean() - r[a & ~te].mean()) * 100; d2 = (r[m & te].mean() - r[a & te].mean()) * 100; dd, tt = G.tdiff(r, t, a, m); hit = d1 * d2 > 0 and abs(tt) >= 3
            print('   %-28s у групі %+6.2f%% / %+6.2f%% (n %d / %d) | різниця з рештою %+6.2f / %+6.2f пп | t %+.1f%s' % (nm, r[m & ~te].mean() * 100, r[m & te].mean() * 100, na, nb, d1, d2, tt, '  ← ЗАРАХОВАНО' if hit else ''))
            if hit:
                hits.append((lab, nm))
    print('\nПорівнянь %d. Зараховано: %s' % (n, hits or 'нічого'))
