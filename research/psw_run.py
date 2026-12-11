"""PSW (HYPOTHESES.md 11.12.2026): PS зі стопом понад 50% і ринковий режим. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/psw_run.py"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
import st_lib as S, ws2_search as W

ST = np.array([0.5, 0.75, 1.0, 1.5, 3.0]); TP = np.array([0.15, 0.30, 0.50]); HD = np.array([336, 720]); EMP = np.empty(0)


def main():
    X, O, ci, t, yr, tr, te, tix, base = W.prep(); full = tr | te; names = S.all_names()
    ge = lambda f, th: np.nan_to_num(X[f], nan=-np.inf) >= th; le = lambda f, th: np.nan_to_num(X[f], nan=np.inf) <= th
    idx = S.dedup_rows(ci, t, np.flatnonzero(full & ge('dtop24', 0.2069) & le('snet24', -0.04195) & ge('npump90', 3)), 168); y = yr[idx]; tt = t[idx]; a = y < 2; b = y == 2
    R = np.full((len(idx), len(ST) * len(TP) * len(HD)), np.nan); MX = np.full(len(idx), np.nan); C14 = np.full(len(idx), np.nan)
    for c_, g in pd.DataFrame({'ci': ci[idx], 't': tt, 'k': np.arange(len(idx))}).groupby('ci'):
        df = S.load_st(names[c_]); df = df.loc[:df.c.last_valid_index()]; t0 = int(df.index[0]); h, l, c = (df[q].values.astype(np.float64) for q in ('h', 'l', 'c')); P = np.cumsum(df.fr.values.astype(np.float64))
        rows = (g.t.values - t0).astype(np.int64); R[g.k.values] = S.cube(h, l, c, P, rows, -1, ST, TP, HD, EMP, EMP.astype(np.int64), S.COST, S.SLIP, True)
        for i, k in zip(rows, g.k.values):
            MX[k] = np.nanmax(h[i + 1:i + 337]) / c[i] - 1; j = min(i + 336, len(c) - 1); C14[k] = c[j] / c[i] - 1
    e = lambda s, tp, hd: (int(np.argmin(abs(ST - s))) * len(TP) + int(np.argmin(abs(TP - tp)))) * len(HD) + int(np.argmin(abs(HD - hd)))
    print('PS: %d угод. Стовпці: навчання / останній рік, %% на угоду | частка стопів | найгірша угода | на задіяну заставу (застава = стоп × позиція)' % len(idx))
    for hd in HD:
        for tp in TP:
            print('  тейк %d%%, до %d діб:' % (tp * 100, hd // 24))
            for s in ST:
                v = R[:, e(s, tp, hd)]; st = v <= -(s - 0.05); m = np.isfinite(v)
                print('     стоп %3d%%: %+6.2f / %+6.2f | стопів %4.1f%% / %4.1f%% | найгірша %+5.0f%% | на заставу %+5.2f%% / %+5.2f%% | плюсових %2.0f%%'
                      % (s * 100, np.nanmean(v[a]) * 100, np.nanmean(v[b]) * 100, st[a & m].mean() * 100, st[b & m].mean() * 100, np.nanmin(v) * 100, np.nanmean(v[a]) / s * 100, np.nanmean(v[b]) / s * 100, (v[m] > 0).mean() * 100))
    hit = MX >= 0.5; print('\nУгод, де ціна торкнулась +50%% за 14 діб: %d. З них пішли далі до +100%%: %d (%.0f%%), до +150%%: %d; на 14-й день ціна була нижче входу: %d (%.0f%%), нижче +50%%: %d (%.0f%%); медіана ціни на 14-й день %+.0f%%'
                            % (hit.sum(), (MX >= 1.0).sum(), (MX >= 1.0).sum() / hit.sum() * 100, (MX >= 1.5).sum(), (C14[hit] < 0).sum(), (C14[hit] < 0).mean() * 100, (C14[hit] < 0.5).sum(), (C14[hit] < 0.5).mean() * 100, np.nanmedian(C14[hit]) * 100))
    print('\n== Ринок ДО входу (третини; навчання / останній рік, %% на угоду PS при стопі 50 / тейку 15 / 14 діб) ==')
    v = O[-1][idx, S.exit_index(-1, 0.5, 0.15, 336)].astype(float)
    for f in ('mkt24', 'mkt168', 'btc24', 'btc168'):
        z = X[f][idx].astype(float); q = np.nanquantile(z[a], [1 / 3, 2 / 3])
        print('  %-28s ' % S.FN[f] + ' | '.join('%s: %+5.1f / %+5.1f' % (lab, v[k & a].mean() * 100, v[k & b].mean() * 100) for lab, k in (('впав (<= %+.1f%%)' % (q[0] * 100), z <= q[0]), ('середина', (z > q[0]) & (z < q[1])), ('виріс (>= %+.1f%%)' % (q[1] * 100), z >= q[1]))))
    B = S.load_st('BTCUSDT'); d = B.c.groupby(B.index // 24).last(); up = (d > d.rolling(50).mean()).shift(1); bu = up.reindex(tt // 24).values.astype(float)
    for lab, k in (('BTC вище середньої за 50 днів', bu == 1), ('BTC нижче середньої', bu == 0)):
        print('  %-32s навчання %4d угод %+5.1f%% | останній рік %4d угод %+5.1f%%' % (lab, (k & a).sum(), v[k & a].mean() * 100, (k & b).sum(), v[k & b].mean() * 100))


if __name__ == '__main__':
    main()
