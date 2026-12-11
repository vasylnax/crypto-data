"""TR3 і OIF (HYPOTHESES.md 11.12.2026). ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/tr3_run.py"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
import st_lib as S, ws2_search as W

EX = [(0.10, 0.15, 72), (0.20, 0.30, 168), (0.30, 0.30, 336), (0.50, 0.50, 720)]


def main():
    X, O, ci, t, yr, tr, te, tix, base = W.prep(); full = tr | te; names = S.all_names(); n = len(t)
    F = {k: np.full(n, np.nan, np.float32) for k in ('dc24', 'da24', 'dp24', 'dc72', 'da72', 'dp72', 'oi24', 'oi72', 'r24', 'r72', 'dn7')}
    order = np.argsort(ci, kind='stable'); st = np.flatnonzero(np.r_[True, ci[order][1:] != ci[order][:-1]]); en = np.r_[st[1:], n]
    for a, b in zip(st, en):
        rows = order[a:b]; df = S.load_st(names[ci[rows[0]]]); df = df.loc[:df.c.last_valid_index()]
        with np.errstate(all='ignore'):
            fmin = (df.l[::-1].rolling(168, min_periods=24).min()[::-1].shift(-1) / df.c - 1)
            G = pd.DataFrame({'dc24': df.crowd - df.crowd.shift(24), 'da24': df.topacc - df.topacc.shift(24), 'dp24': df.toppos - df.toppos.shift(24), 'dc72': df.crowd - df.crowd.shift(72),
                              'da72': df.topacc - df.topacc.shift(72), 'dp72': df.toppos - df.toppos.shift(72), 'oi24': df.oi / df.oi.shift(24) - 1, 'oi72': df.oi / df.oi.shift(72) - 1,
                              'r24': df.c / df.c.shift(24) - 1, 'r72': df.c / df.c.shift(72) - 1, 'dn7': fmin}).reindex(t[rows])
        for k in F:
            F[k][rows] = G[k].values
    q = {k: {p: float(np.nanquantile(F[k][tr], p)) for p in (0.67, 0.8)} for k in ('dc24', 'da24', 'dp24', 'dc72', 'da72', 'dp72')}
    g = lambda k, th: np.nan_to_num(F[k], nan=-np.inf) >= th; le = lambda k, th: np.nan_to_num(F[k], nan=np.inf) <= th
    EV = {}
    for w in ('24', '72'):
        for p, lab in ((0.67, ''), (0.8, ' сильно')):
            EV['TR3: усі три ratio ростуть за %s год%s' % (w, lab)] = (g('dc' + w, max(q['dc' + w][p], 1e-9)) & g('da' + w, max(q['da' + w][p], 1e-9)) & g('dp' + w, max(q['dp' + w][p], 1e-9)), 'r' + w)
    for oi_th, r_th in ((0.15, -0.05), (0.15, -0.10), (0.30, -0.05), (0.30, -0.10)):
        EV['OIF: OI за 24 год >= +%d%%, ціна за 24 год <= %d%%' % (oi_th * 100, r_th * 100)] = (g('oi24', oi_th) & le('r24', r_th), None)
    EV['OIF: OI за 72 год >= +30%, ціна за 24 год <= -5%'] = (g('oi72', 0.30) & le('r24', -0.05), None)
    tmid = int(np.median(np.unique(t[te]))); print('пороги зміни ratio (67%% / 80%% навчання): ' + ', '.join('%s %.3f / %.3f' % (k, v[0.67], v[0.8]) for k, v in q.items()))
    base7 = float(np.nanmean(F['dn7'][full] <= -0.30)) * 100
    for nm, (m, rk) in EV.items():
        idx = S.dedup_rows(ci, t, np.flatnonzero(full & m), 168); y = yr[idx]; a = y < 2; b = y == 2; best = None
        print('\n%s: угод навчання %d, останній рік %d' % (nm, a.sum(), b.sum()))
        for stp, tp, hd in EX:
            e = S.exit_index(-1, stp, tp, hd); v = O[-1][idx, e].astype(float); x = v - base[-1][tix[idx], e]
            x0 = x[y == 0].mean() if (y == 0).any() else np.nan; x1 = x[y == 1].mean() if (y == 1).any() else np.nan; tx = S.tweek(x[a], t[idx][a]) if a.sum() > 5 else np.nan
            ok = a.sum() >= 200 and x0 > 0 and x1 > 0 and tx >= 3
            print('   %-28s навчання %+6.2f%% на угоду, надлишок %+5.2f в.п. (роки %+.1f / %+.1f), t %.1f %s' % (S.exit_names(-1)[e], v[a].mean() * 100, x[a].mean() * 100, x0 * 100, x1 * 100, tx, '← відбір' if ok else ''))
            if ok and (best is None or tx > best[0]):
                best = (tx, e)
        if best:
            e = best[1]; v = O[-1][idx, e].astype(float)[b]; x = v - base[-1][tix[idx], e][b]; tt = t[idx][b]; h1, h2 = v[tt < tmid], v[tt >= tmid]
            ok = len(v) >= 60 and v.mean() >= 0.01 and x.mean() > 0 and S.tweek(x, tt) >= 2 and h1.mean() > 0 and h2.mean() > 0
            print('   ПЕРЕВІРКА %s: %d угод, %+.2f%% на угоду, надлишок %+.2f в.п. (t %.1f), половини %+.1f / %+.1f, плюсових %.0f%% → %s'
                  % (S.exit_names(-1)[e], len(v), v.mean() * 100, x.mean() * 100, S.tweek(x, tt), h1.mean() * 100, h2.mean() * 100, (v > 0).mean() * 100, 'ЗАРАХОВАНО' if ok else 'ні'))
        else:
            print('   відбір на навчанні не пройдено — перевірку не відкриваю')
        d7 = F['dn7'][idx]; e = S.exit_index(-1, 0.2, 0.3, 168); v = O[-1][idx, e].astype(float)
        if nm.startswith('OIF'):
            print('   описово: за 7 діб ціна падала ще на 30%%+ у %.1f%% випадків (звичайно %.1f%%); на 15%%+ у %.0f%% (звичайно %.0f%%)' % (np.nanmean(d7 <= -0.30) * 100, base7, np.nanmean(d7 <= -0.15) * 100, np.nanmean(F['dn7'][full] <= -0.15) * 100))
        else:
            r = F[rk][idx]; print('   описово (20 / 30%% / 7 діб): ціна за те саме вікно падала: %d угод %+.2f%% (надлишок %+.2f) | росла: %d угод %+.2f%% (надлишок %+.2f)'
                                  % ((r < 0).sum(), v[r < 0].mean() * 100, (v - base[-1][tix[idx], e])[r < 0].mean() * 100, (r >= 0).sum(), v[r >= 0].mean() * 100, (v - base[-1][tix[idx], e])[r >= 0].mean() * 100))


if __name__ == '__main__':
    main()
