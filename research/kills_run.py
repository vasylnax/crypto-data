"""KILLS (HYPOTHESES.md 24.12.2026): чи спрацьовують умови зупинки L1 / LF / PS випадково на моделі нового набору.
ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/kills_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, rob_run as RB

MIX = dict(L1=(750, 8), LF=(150, 16), PS=(550, 10)); KILL = dict(L1=(20, 1500), LF=(12, 800), PS=(12, 1800)); M3, M6 = 2190, 4380


def main():
    C = RB.cands().reset_index(drop=True); SUP = S.supply_hist(); dil = np.full(len(C), np.nan); d = (C.t.values // 24).astype(int)
    for s, ix in C[C.k == 'LF'].groupby('s').groups.items():
        sup = SUP.get(s)
        if sup is None or not len(sup): continue
        sv = sup.reindex(range(int(sup.index.min()), int(sup.index.max()) + 1)).ffill(limit=5); ix = np.asarray(ix); a = sv.reindex(d[ix] - 1).values; b = sv.reindex(d[ix] - 91).values; dil[ix] = np.where((a > 0) & (b > 0), a / b - 1, np.nan)
    C = C[~((C.k.values == 'LF') & (dil >= .109))].reset_index(drop=True)
    for k, (usd, slots) in MIX.items(): RB.CFG[k]['usd'] = usd; RB.CFG[k]['slots'] = slots
    T, _ = RB.run(C, [k for k in RB.PRIO if k in MIX], ('L1', 'LF'), 0)
    for k in ('L1', 'LF', 'PS'):
        g = T[T.k == k].sort_values('tx'); r = g.r.values * 100; u = g.r.values * MIX[k][0]; tx = g.tx.values; n = len(r); kn, ku = KILL[k]
        c = np.cumsum(u); dd = np.maximum.accumulate(np.maximum(c, 0)) - c
        print('\n== %s: %d угод за %.1f року, на угоду %+.1f%% (розкид %.0f%%), у плюсі %.0f%%, разом %+.0f$; найгірша просадка від піку $%.0f; найгірша сума від будь-якого старту $%.0f ==' % (
            k, n, (tx[-1] - tx[0]) / 8760, r.mean(), r.std(), 100 * (r > 0).mean(), u.sum(), dd.max(), min((c[j:] - (c[i - 1] if i else 0)).min() for i in range(n) for j in [i])))
        res = []
        for i in range(n):
            if tx[-1] - tx[i] < M6: break                                  # потрібні щонайменше пів року попереду
            cu = np.cumsum(u[i:]); cr = np.cumsum(r[i:]) / np.arange(1, n - i + 1); m = np.arange(1, n - i + 1)
            ka = np.where((m >= kn) & (cr < 0))[0]; ks = np.where(cu <= -ku)[0]; j = min(ka[0] if len(ka) else 10 ** 9, ks[0] if len(ks) else 10 ** 9)
            if j == 10 ** 9: res.append((0, 0, None, None, None)); continue
            tj = tx[i + j]; aft = u[i + j + 1:][(tx[i + j + 1:] - tj) <= M6].sum(); full6 = (tx[-1] - tj) >= M6
            res.append((int(tj - tx[i] <= M3), int(tj - tx[i] <= M6), 'середнє' if (len(ka) and ka[0] == j) else 'сума', j + 1, aft if full6 else None))
        R = pd.DataFrame(res, columns=['k3', 'k6', 'why', 'at', 'aft']); hit = R[R.why.notna()]
        print('  запусків %d: зупинка за перші 3 міс. — %.0f%%, за 6 міс. — %.0f%%, будь-коли — %.0f%%; із них через «середнє < 0» %.0f%%, через суму %.0f%%; медіанна угода спрацювання №%.0f' % (
            len(R), 100 * R.k3.mean(), 100 * R.k6.mean(), 100 * R.why.notna().mean(), 100 * (hit.why == 'середнє').mean() if len(hit) else 0, 100 * (hit.why == 'сума').mean() if len(hit) else 0, hit['at'].median() if len(hit) else 0))
        a = hit.aft.dropna()
        if len(a): print('  після спрацювання за наступні 6 міс. модель заробила б у середньому %+.0f$ (у плюсі %.0f%% випадків; найгірше %+.0f$) — це те, що зупинка відбирає' % (a.mean(), 100 * (a > 0).mean(), a.min()))
        # зупинка лише за просадкою від піку: як часто
        for lim in sorted({ku, int(round(dd.max() * 1.1, -2)), int(round(dd.max() * 0.75, -2))}):
            cnt = 0; tot = 0
            for i in range(n):
                if tx[-1] - tx[i] < M6: break
                cu = np.cumsum(u[i:]); pk = np.maximum.accumulate(np.maximum(cu, 0)); j = np.where(pk - cu >= lim)[0]; tot += 1; cnt += bool(len(j) and tx[i + j[0]] - tx[i] <= M6)
            print('  лише просадка від піку >= $%d: спрацьовує за 6 міс. у %.0f%% запусків' % (lim, 100 * cnt / tot))


if __name__ == '__main__':
    main()
