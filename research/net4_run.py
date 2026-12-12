"""NET4 і NET5 (HYPOTHESES.md 12.12.2026): мережа монети, коли місця зайняті. v2 — мотор rob_run.py; L1 — кеш lstop6_run.py.
ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/net4_run.py"""
import os, sys, pickle, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, rob_run as RB, lstop6_run as X, net_run as N

D = lambda y, m: int(pd.Timestamp(y, m, 1).timestamp() // 3600); P = [D(2023, 11), D(2024, 11), D(2025, 11), D(2027, 1)]


def v2res(C, use, half=(), seeds=range(5)):
    """Медіана за зернами: $ v2 за трьома роками, просадка v2, угод v2, пропущено через місця; half — монети з половинним розміром."""
    out = []
    for sd in seeds:
        T, skip = RB.run(C, use, (), sd); g = T[T.k == 'v2'].sort_values('tx'); usd = g.r.values * np.where(g.s.isin(half), 500, 1000); eq = np.cumsum(usd)
        out.append([*[usd[(g.t.values >= P[i]) & (g.t.values < P[i + 1])].sum() for i in range(3)], (np.maximum.accumulate(np.r_[0, eq]) - np.r_[0, eq]).max(), len(g), skip['v2']['slots'], float(np.sum(T[T.k != 'v2'].r.values * np.array([RB.CFG[k]['usd'] for k in T[T.k != 'v2'].k.values], float)))])
    return np.median(np.array(out, float), axis=0)


def slots_r(rows, multi, R):
    op = []; tk = []
    for t, ci, pnl, e, k in sorted(rows):
        op = [(ee, cc) for ee, cc in op if ee > t]
        if len(op) >= 8 - (R if multi[k] else 0) or any(cc == ci for ee, cc in op):
            continue
        op.append((e, ci)); tk.append((t, pnl, e, k))
    return np.array(tk, float)


if __name__ == '__main__':
    names = S.all_names(); G = N.coin_groups(); C = RB.cands(); V = C[C.k == 'v2']; rng = np.random.default_rng(7)
    bsc = {names[i] for i in np.flatnonzero(G['bsc'] == 1)}; one = {names[i] for i in np.flatnonzero(G['multi'] == 0)}; nb = int(V.s.isin(bsc).sum())
    print('=== NET4: v2 ===\nсигналів v2 %d на %d монетах; з них BNB Chain %d (%.0f%%) на %d монетах' % (len(V), V.s.nunique(), nb, nb / len(V) * 100, V[V.s.isin(bsc)].s.nunique()))
    A = v2res(V, ['v2']); B = v2res(V[~V.s.isin(bsc)], ['v2']); H = v2res(V, ['v2'], half=bsc); f = lambda lab, r: print('%-28s угод %4d | пропущено через місця %4d | $ %+6.0f / %+6.0f / %+6.0f | разом %+6.0f | просадка $%4.0f' % (lab, r[4], r[5], r[0], r[1], r[2], r[:3].sum(), r[3]))
    f('А: усі (як зараз)', A); f('Б: без BNB Chain', B); f('В: BNB Chain по $500', H)
    T, _ = RB.run(V, ['v2'], (), 0)
    for lab, m in (('BNB Chain, одна мережа', T.s.isin(bsc) & T.s.isin(one)), ('BNB Chain, кілька мереж', T.s.isin(bsc) & ~T.s.isin(one)), ('решта', ~T.s.isin(bsc))):
        g = T[m]; print('  узяті угоди, %-24s n %4d | на угоду %s | стопів %.0f%%' % (lab, len(g), ' / '.join('%+.2f%% (%d)' % (g[(g.t >= P[i]) & (g.t < P[i + 1])].r.mean() * 100, ((g.t >= P[i]) & (g.t < P[i + 1])).sum()) for i in range(3)), (g.r < -0.07).mean() * 100))
    gain = B[:3].sum() - A[:3].sum(); a0 = v2res(V, ['v2'], seeds=[0])[:3].sum(); coins = np.array(sorted(V.s.unique())); cnt = V.s.value_counts(); pl = []
    for _ in range(200):
        for _try in range(50):
            pick = []; tot = 0
            for s in rng.permutation(coins):
                if tot >= nb * 0.9:
                    break
                if tot + cnt[s] <= nb * 1.1:
                    pick.append(s); tot += cnt[s]
            if nb * 0.9 <= tot <= nb * 1.1:
                break
        pl.append(v2res(V[~V.s.isin(pick)], ['v2'], seeds=[0])[:3].sum() - a0)
    pl = np.array(pl); b0 = v2res(V[~V.s.isin(bsc)], ['v2'], seeds=[0])[:3].sum() - a0
    print('плацебо (200 випадкових наборів монет з такою самою кількістю сигналів): приріст Б %+.0f $ (за зерном 0: %+.0f); випадкові — медіана %+.0f, 95-й перцентиль %+.0f; перцентиль Б %.0f' % (gain, b0, np.median(pl), np.quantile(pl, .95), (pl < b0).mean() * 100))
    RB.CFG['LF']['usd'] = 150; use = ['L1', 'v2', 'LF']; L = C[C.k.isin(use)]
    for lab, cc in (('усі', L), ('v2 без BNB Chain', L[~((L.k == 'v2') & L.s.isin(bsc))])):
        r = v2res(cc, use); print('разом L1 + v2 + LF, %-17s v2: угод %4d, $ %+6.0f / %+6.0f / %+6.0f (разом %+6.0f) | L1 + LF разом $%+.0f' % (lab + ':', r[4], r[0], r[1], r[2], r[:3].sum(), r[6]))

    print('\n=== NET5: L1, резерв місць для монет однієї мережі ===')
    REC = pickle.load(open('/tmp/ws3/lstop6_rec.pkl', 'rb')); Tt = np.array([r['t'] for r in REC]); split = int(np.median(Tt)); ci = np.array([r['ci'] for r in REC]); sm = [X.sim(r, .34) for r in REC]; rows = [(r['t'], r['ci'], *sm[k][:2], k) for k, r in enumerate(REC)]
    mc = G['multi'] == 1; multi = mc[ci]; base = X.stat(X.slots(rows), split); print('зараз: угод %d | $ %+.0f / %+.0f | просадка $%.0f | сигналів монет на кількох мережах %d із %d' % (base[3], base[0], base[1], base[2], multi.sum(), len(REC)))
    cs = np.unique(ci); real = {}
    for R in (1, 2, 3):
        s = X.stat(slots_r(rows, multi, R), split); real[R] = s[0] + s[1] - base[0] - base[1]
        print('резерв %d: угод %d | $ %+.0f / %+.0f | просадка $%.0f | приріст %+.0f%s' % (R, s[3], s[0], s[1], s[2], real[R], '  ← більше в обох половинах' if s[0] > base[0] and s[1] > base[1] else ''))
    pl = {R: [] for R in real}
    for _ in range(200):
        lab = dict(zip(cs, rng.permutation(mc[cs]))); m2 = np.array([lab[c] for c in ci])
        for R in real:
            s = X.stat(slots_r(rows, m2, R), split); pl[R].append(s[0] + s[1] - base[0] - base[1])
    print('плацебо (200 випадкових розміток монет): ' + ' | '.join('R=%d: справжній %+.0f, випадкові медіана %+.0f, 95-й %+.0f, перцентиль %.0f' % (R, real[R], np.median(pl[R]), np.quantile(pl[R], .95), (np.array(pl[R]) < real[R]).mean() * 100) for R in real))
