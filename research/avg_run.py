"""AVG (HYPOTHESES.md 10.12.2026): усереднення в лонгу-кандидаті A. Потрібен /tmp/omb_base.pkl і /tmp/bth_*."""
import itertools, math, os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
from numba import njit
import bth_lib as L
from search_run import DIRS, COST, SLIP


@njit(cache=True)
def sim(h, l, c, fr, i, add_w, add_d, tp, stop, hold):
    """Повертає ($ результат на $1000 першого входу, $ задіяно)."""
    e1 = c[i]; N = len(c)
    if not (e1 > 0) or i + hold + 1 >= N:
        return np.nan, np.nan
    q1 = 1000.0 / e1; q2 = 0.0; cost = 1000.0; addp = e1 * (1 - add_d); stp = e1 * (1 - stop) if stop < 1 else -1.0
    fund = 0.0; added = False
    for j in range(i + 1, i + hold + 1):
        hj = h[j]; lj = l[j]
        if not (hj > 0) or not (lj > 0):
            continue
        if j >= i + 2:
            fund += fr[j] * (q1 + q2) * c[j - 1]
        just = False
        if add_w > 0 and not added and lj <= addp:
            q2 = add_w * 1000.0 / addp; cost += add_w * 1000.0; added = True; just = True
        q = q1 + q2; avg = cost / q
        if stp > 0 and lj <= stp:
            val = q * stp
            return val - cost - cost * COST - val * SLIP - fund, cost
        if not just and hj >= avg * (1 + tp):
            val = q * avg * (1 + tp)
            return val - cost - cost * COST - fund, cost
    k = i + hold
    while k > i and not (c[k] > 0):
        k -= 1
    q = q1 + q2; val = q * c[k]
    return val - cost - cost * COST - fund, cost


def main():
    B = pd.read_pickle('/tmp/omb_base.pkl'); A = B[B.from_lo90 >= 0.865].copy()
    print('подій A: %d (П0 %d, П1 %d, П2 %d, П3 %d)' % (len(A), *(int((A.p == p).sum()) for p in range(4))))
    P = {}
    for r in A.itertuples():
        k = (r.s, r.yi)
        if k not in P:
            df = L.load('%s/%s.npz' % (DIRS[r.yi][0], r.s)); ix = pd.RangeIndex(int(df.index.min()), int(df.index.max()) + 1); df = df.reindex(ix); df['fr'] = df.fr.fillna(0.0)
            P[k] = (int(ix[0]), *(df[c].values.astype(np.float64) for c in ('h', 'l', 'c', 'fr')))
    grid = [(0, 0.0)] + [(w, d) for w in (1, 2, 3) for d in (0.10, 0.15, 0.20, 0.25, 0.30, 0.40)]
    res = []
    for (w, d), tp, st in itertools.product(grid, (0.10, 0.20, 0.30, 0.50, 1.00), (0.30, 0.40, 0.50, 0.60, 1.0)):
        if w and st < 1 and st <= d:
            continue
        pnl = []; cap = []
        for r in A.itertuples():
            t0, h, l, c, fr = P[(r.s, r.yi)]
            x, cp = sim(h, l, c, fr, r.t - t0, w, d, tp, st, 336); pnl.append(x); cap.append(cp)
        pnl = np.array(pnl); cap = np.array(cap); cmax = 1000 * (1 + w)
        row = dict(w=w, d=d, tp=tp, st=st, n=int(np.isfinite(pnl).sum()))
        for p in (1, 2, 3):
            m = (A.p.values == p) & np.isfinite(pnl); row['П%d' % p] = pnl[m].mean() / cmax * 100
        m = (A.p.values >= 1) & np.isfinite(pnl)
        row.update(all=pnl[m].mean() / cmax * 100, usd=pnl[m].mean(), worst=pnl[m].min(), p5=np.percentile(pnl[m], 5), win=(pnl[m] > 0).mean() * 100,
                   added=(cap[m] > 1000).mean() * 100 if w else 0, cap=cmax)
        res.append(row)
    R = pd.DataFrame(res); base = R[R.w == 0]; bb = base.sort_values('all', ascending=False).iloc[0]
    print('найкраща база без докупки: тейк %d%%, стоп %s → %+.2f%% на задіяний $ (П1 %+.2f, П2 %+.2f, П3 %+.2f), $%+.0f на угоду, найгірша $%.0f'
          % (bb.tp * 100, '%d%%' % (bb.st * 100) if bb.st < 1 else 'нема', bb['all'], bb['П1'], bb['П2'], bb['П3'], bb.usd, bb.worst))
    av = R[R.w > 0].copy()
    av['ok'] = (av['П1'] > bb['П1']) & (av['П2'] > bb['П2']) & (av['П3'] > bb['П3'])
    print('варіантів з докупкою: %d; кращі за найкращу базу в усіх трьох періодах: %d' % (len(av), av.ok.sum()))
    pd.set_option('display.width', 250)
    show = lambda X: print(X.assign(d=(X.d * 100).round(0), tp=(X.tp * 100).round(0), st=X.st.map(lambda v: '%d%%' % (v * 100) if v < 1 else 'нема'))[
        ['w', 'd', 'tp', 'st', 'П1', 'П2', 'П3', 'all', 'usd', 'win', 'added', 'worst', 'p5', 'cap']].round(1).to_string(index=False))
    print('\nТОП-12 з докупкою за заробітком на задіяний $:'); show(av.sort_values('all', ascending=False).head(12))
    print('\nТОП-6 бази без докупки:'); show(base.sort_values('all', ascending=False).head(6))
    R.to_pickle('/tmp/avg_res.pkl')


if __name__ == '__main__':
    main()
