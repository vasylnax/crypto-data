"""PSM (HYPOTHESES.md 11.12.2026): PS — вихід, коли росте індекс альтів. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/psm_run.py"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
import st_lib as S, ws2_search as W


def market_index(names):
    B = S.load_st('BTCUSDT'); t0, t1 = int(B.index.min()), int(B.index.max()); ix = pd.RangeIndex(t0, t1 + 1); R = np.full((len(names), len(ix)), np.nan, np.float32)
    for k, s in enumerate(names):
        df = S.load_st(s)
        if df is not None:
            c = df.c.reindex(ix); R[k] = (c / c.shift(1) - 1).values
    with np.errstate(all='ignore'):
        med = np.nanmedian(R, axis=0)
    return pd.Series(np.cumprod(1 + np.nan_to_num(med)), index=ix)


def main():
    X, O, ci, t, yr, tr, te, tix, base = W.prep(); full = tr | te; names = S.all_names(); M = market_index(names)
    ge = lambda f, th: np.nan_to_num(X[f], nan=-np.inf) >= th; le = lambda f, th: np.nan_to_num(X[f], nan=np.inf) <= th
    idx = S.dedup_rows(ci, t, np.flatnonzero(full & ge('dtop24', 0.2069) & le('snet24', -0.04195) & ge('npump90', 3)), 168); e0 = S.exit_index(-1, 0.5, 0.15, 336); v = O[-1][idx, e0].astype(float); y = yr[idx]; a = y < 2; b = y == 2
    TH = (0.05, 0.08, 0.12); R = {th: v.copy() for th in TH}; FIRED = {th: np.zeros(len(idx), bool) for th in TH}; pre3 = np.full(len(idx), np.nan); fwd = np.full(len(idx), np.nan)
    for c_, g in pd.DataFrame({'ci': ci[idx], 't': t[idx], 'k': np.arange(len(idx))}).groupby('ci'):
        df = S.load_st(names[c_]); df = df.loc[:df.c.last_valid_index()]; t0 = int(df.index[0]); n = len(df); h, l, c, fr = (df[q].values.astype(np.float64) for q in ('h', 'l', 'c', 'fr')); m = M.reindex(df.index).values
        for t_, k in zip(g.t.values, g.k.values):
            i = int(t_) - t0; en = c[i]; pre3[k] = m[i] / m[i - 72] - 1 if i >= 72 else np.nan; fwd[k] = m[min(i + 336, n - 1)] / m[i] - 1
            done = {th: False for th in TH}
            for q in range(i + 1, min(i + 337, n)):
                if not (h[q] > 0):
                    continue
                if h[q] >= en * 1.5 or l[q] <= en * 0.85:
                    break                                           # стоп або тейк раніше — результат як у базі
                for th in TH:
                    if not done[th] and m[q] / m[i] - 1 >= th and c[q] > 0:
                        done[th] = True; FIRED[th][k] = True; R[th][k] = 1 - c[q] / en - S.COST - S.SLIP + fr[i + 2:q + 1].sum()
                if all(done.values()):
                    break
    f = lambda z, m: z[m].mean() * 100
    print('PS, %d угод. База: навчання %+.2f%%, останній рік %+.2f%%' % (len(idx), f(v, a), f(v, b)))
    for th in TH:
        r = R[th]; k = FIRED[th]; ok = f(r, a) >= f(v, a) + 0.5 and f(r, b) >= f(v, b) + 0.5
        print('  вихід, коли індекс альтів від входу +%2.0f%%: навчання %+.2f%%, останній рік %+.2f%% | спрацювало в %3d угодах (%.0f%%): з виходом %+.1f%%, без нього було б %+.1f%% → %s'
              % (th * 100, f(r, a), f(r, b), k.sum(), k.mean() * 100, r[k].mean() * 100, v[k].mean() * 100, 'ЗАРАХОВАНО' if ok else 'ні'))
    k = pre3 < 0.05; ok = f(v, a & k) >= f(v, a) + 0.5 and f(v, b & k) >= f(v, b) + 0.5
    print('  не входити, якщо індекс за 3 доби >= +5%%: лишається %d угод: навчання %+.2f%%, останній рік %+.2f%%; відкинуті %d: %+.2f%% / %+.2f%% → %s' % (k.sum(), f(v, a & k), f(v, b & k), (~k).sum(), f(v, a & ~k), f(v, b & ~k), 'ЗАРАХОВАНО' if ok else 'ні'))
    q = np.nanquantile(fwd, [1 / 3, 2 / 3]); print('  довідка — індекс альтів за 14 діб ПІСЛЯ входу: впав (<= %+.0f%%): PS %+.1f%%; середина: %+.1f%%; виріс (>= %+.0f%%): PS %+.1f%%' % (q[0] * 100, f(v, fwd <= q[0]), f(v, (fwd > q[0]) & (fwd < q[1])), q[1] * 100, f(v, fwd >= q[1])))
    print('  кореляція «індекс за 3 доби до входу» ↔ «індекс за 14 діб після»: %.2f; «за 7 діб до» ↔ «після»: %.2f' % (np.corrcoef(pre3[np.isfinite(pre3)], fwd[np.isfinite(pre3)])[0, 1], np.corrcoef(np.nan_to_num(X['mkt168'][idx]), fwd)[0, 1]))


if __name__ == '__main__':
    main()
