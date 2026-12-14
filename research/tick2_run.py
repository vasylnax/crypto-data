"""TICK-2 (HYPOTHESES.md 14.12.2026): детектор сплеску покупок на невідібраних днях. Дані: /tmp/tick/min/<SYM>.npz. python3 research/tick2_run.py"""
import json, os
import numpy as np, pandas as pd

D = '/tmp/tick/min'; DET = (('K=5', 5, 1), ('K=10', 10, 1), ('K=20', 20, 1), ('K=50', 50, 1), ('K=5, дві хвилини', 5, 2)); COST = .0015


def load(sym):
    z = np.load(os.path.join(D, sym + '.npz')); m = z['m']; m0 = m[0]; n = int(m[-1] - m0 + 1); i = m - m0
    c = np.full(n, np.nan); o = np.full(n, np.nan); b = np.zeros(n); s = np.zeros(n); c[i] = z['c']; o[i] = z['o']; b[i] = z['buy']; s[i] = z['sell']
    c = pd.Series(c).ffill().values; o = np.where(np.isfinite(o), o, np.r_[np.nan, c[:-1]])
    return m0, o, c, b, s


if __name__ == '__main__':
    plan = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tick2_plan.json'))); syms = [s for s in plan['syms'] if os.path.exists(os.path.join(D, s + '.npz'))]
    print('монет із даними', len(syms), 'із', len(plan['syms'])); R = {d[0]: [] for d in DET}; pumps = 0; caught = {d[0]: 0 for d in DET}; days = 0
    for k, sym in enumerate(syms):
        m0, o, c, b, s = load(sym); n = len(c); v = b + s; med = pd.Series(v).rolling(720, min_periods=360).median().shift(1).values; imb = (b - s) / np.maximum(v, 1e-9); days += n / 1440
        hh = np.arange(0, n - 60, 60); pm = [h for h in hh if np.isfinite(o[h]) and c[h + 59] / o[h] - 1 >= .10]; pumps += len(pm)
        for name, K, cons in DET:
            ok = (b >= K * med) & (med > 0) & (imb >= .3)
            if cons == 2:
                ok = ok & np.r_[False, ok[:-1]]
            last = -10**9; ent = []
            for i in np.flatnonzero(ok):
                if i - last < 60 or i + 1 >= n or not np.isfinite(o[i + 1]):
                    continue
                last = i; e = o[i + 1]; r = [c[i + j] / e - 1 - COST if i + j < n else np.nan for j in (10, 60, 240)]
                R[name].append((k < len(syms) // 2, (m0 + i) // 1440, *r, np.nanmax(c[i + 1:i + 61]) / e - 1 if i + 61 < n else np.nan)); ent.append(i)
            ent = np.array(ent); caught[name] += sum(1 for h in pm if len(ent) and ((ent >= h - 60) & (ent < h + 10)).any())
    print('монето-днів %.0f; годинних пампів >= 10%%: %d' % (days, pumps))
    for name, _, _ in DET:
        A = pd.DataFrame(R[name], columns=['a', 'day', 'r10', 'r60', 'r240', 'mx']); out = []
        for lab, g in (('перші 20', A[A.a]), ('інші 20', A[~A.a]), ('усі', A)):
            d = g.groupby('day').r60.mean(); t = d.mean() / d.std() * np.sqrt(len(d)) if len(d) > 2 and d.std() > 0 else 0
            out.append('%s: %d спрац., 10 хв %+.2f%%, 60 хв %+.2f%% (медіана %+.2f%%, t %+.1f), 4 год %+.2f%%' % (lab, len(g), g.r10.mean() * 100, g.r60.mean() * 100, g.r60.median() * 100, t, g.r240.mean() * 100))
        print('%-18s | %s | на монету на добу %.2f | далі +10%% за годину: %.1f%% спрацювань | спіймано пампів %d із %d' % (name, ' | '.join(out), len(A) / days, (A.mx >= .10).mean() * 100, caught[name], pumps))
