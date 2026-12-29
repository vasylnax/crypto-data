"""HTX (HYPOTHESES.md 29.12.2026): перебір виходів паперових HL (L19) і TA — вибір на навчанні, перевірка на останньому році. Умови входу без змін.
Спершу research/nf_build.py, research/hold_prep.py, research/hold2_build.py. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/htx_run.py"""
import os, sys, itertools, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, ws2_search as W, rob_run as RB, dx_run as DX

INF = np.inf; NT = 1e9; NRUN = 15
RULES = {  # правило: (бік, база (стоп, тейк, год), стопи, тейки, строки)
    'HL': (1, (.50, 1.0, 336), (.30, .40, .50), (.30, .50, 1.0, 1.5, NT), (168, 336, 720)),
    'TA': (-1, (.50, .15, 720), (.30, .50, .70), (.10, .15, .20, .30, .50), (168, 336, 720)),
}
lab = lambda c: 'стоп %d%% / %s / %d діб' % (c[0] * 100, 'без тейка' if c[1] >= NT else 'тейк %d%%' % (c[1] * 100), c[2] // 24)


def main():
    assert S.CG3
    X, OL, OS, ci, t = W.load(); full = np.isfinite(OL).all(1) & np.isfinite(OS).all(1); del OL, OS
    Z = np.load('/tmp/ws3/hold2.npz'); NF = np.load('/tmp/ws3/nf.npz'); names = np.array(S.all_names())
    ge = lambda v, th: np.nan_to_num(v, nan=-INF) >= th; le = lambda v, th: np.nan_to_num(v, nan=INF) <= th
    M = {'HL': ge(NF['fsum24'], 0.030139999464154243) & le(Z['top1'], 0.2016770988702774),
         'TA': ge(X['from_lo90'], .5812) & ge(NF['topacc'], 3.171)}
    for k, (side, b0, SS, TT, HH) in RULES.items():
        idx = np.flatnonzero(full & M[k]); tl = X['tail'][idx] > 0; cs = ci[idx]; ts = t[idx]
        P = {int(c_): DX.paths(int(c_)) for c_ in np.unique(cs)}
        print('\n=== %s: рядків-кандидатів %d, монет %d' % (k, len(idx), len(P)), flush=True)
        RB.CFG[k] = dict(usd=300, slots=6, lev=1, side=side)
        if k not in RB.PRIO:
            RB.PRIO.append(k)
        grid = list(itertools.product(SS, TT, HH)); R = {}
        for c in grid:
            rows = []
            for j in range(len(idx)):
                c_ = int(cs[j]); t0, (h, l, cl), Pf = P[c_]
                r, jx = DX.dyn(h, l, cl, Pf, int(ts[j]) - t0, side, c[0], c[1], c[2], 0, 0., 0., S.COST, S.SLIP, bool(tl[j]))
                if jx >= 0 and np.isfinite(r):
                    rows.append((k, names[c_], int(ts[j]), int(jx + t0), r))
            CH = pd.DataFrame(rows, columns=['k', 's', 't', 'tx', 'r']); res = []
            for sd in range(NRUN):
                T, _ = RB.run(CH.sample(frac=1, random_state=sd).reset_index(drop=True), [k], (), sd); pnl = T.r.values * 300; trn = T.t.values < S.T_L; o = np.argsort(T.tx.values)
                def dd(mask):
                    e = np.cumsum(pnl[o][mask[o]]); return float((np.maximum.accumulate(e) - e).max()) if len(e) else 0.0
                res.append([pnl[trn].sum(), pnl[~trn].sum(), dd(trn), dd(np.ones(len(T), bool)), len(T), T.r.mean() * 100, (T.r > 0).mean() * 100, ((T.tx - T.t) / 24).mean()])
            a = np.array(res); R[c] = np.r_[np.median(a, 0), np.percentile(a[:, 1], 25), np.percentile(a[:, 1], 75)]
        b = R[b0]
        fmt = lambda c, q: '%-34s навчання %+6.0f | останній рік %+6.0f (%+.0f…%+.0f) | просадка навч. $%4.0f, уся $%4.0f | угод %3.0f, на угоду %+5.1f%%, плюсових %2.0f%%, тримали %.1f діб' % (lab(c), q[0], q[1], q[8], q[9], q[2], q[3], q[4], q[5], q[6], q[7])
        print('БАЗА   ' + fmt(b0, b))
        ok = [c for c in grid if R[c][2] <= b[2] * 1.1]
        best = max(ok, key=lambda c: R[c][0]); q = R[best]

        def neigh(c):
            out = []
            for ax, vals in enumerate((SS, TT, HH)):
                i = vals.index(c[ax])
                for j in (i - 1, i + 1):
                    if 0 <= j < len(vals):
                        n = list(c); n[ax] = vals[j]; out.append(tuple(n))
            return out
        nb = np.mean([R[n][0] for n in neigh(best)])
        print('ОБРАНО ' + fmt(best, q))
        if best == b0:
            print('→ вихід уже найкращий (обрана клітинка = база)')
        else:
            c1 = q[1] >= b[1] * 1.10 if b[1] > 0 else q[1] > b[1]; c2 = q[3] <= b[3] * 1.1; c3 = nb >= b[0]; c4 = q[4] >= b[4] * .8
            print('умови: (1) останній рік >= +10%% до бази: %s | (2) просадка: %s | (3) сусіди на навчанні %+.0f проти бази %+.0f: %s | (4) угод: %s → %s' % (
                c1, c2, nb, b[0], c3, c4, 'КРАЩИЙ ВИХІД' if (c1 and c2 and c3 and c4) else 'не пройшов'))
        print('усі клітинки (за $ навчання):')
        for c in sorted(grid, key=lambda c: -R[c][0]):
            print('   ' + fmt(c, R[c]) + ('  ← база' if c == b0 else ''))


if __name__ == '__main__':
    main()
