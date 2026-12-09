"""AK5: сплеск потоків на біржах + тонкий стакан + малий OI (ідея користувача; HYPOTHESES.md 09.12.2026). Дані: bt-ark потоки, /tmp/bd_local глибина стакана, /tmp/bth_* годинні."""
import os, re, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd, crowd_run as C, ark_run as A


def main():
    T = A.load()['tokens']; rows = []
    for sym, tok in T.items():
        f = '/tmp/bd_local/%s.npz' % sym
        if not os.path.exists(f):
            continue
        try:
            D = C.series(sym)
        except Exception:  # noqa: BLE001
            continue
        mult = float(re.match(r'^(1000000|10000|1000)?', sym).group(1) or 1); pa = tok.get('price') or 0; pf = float(D.c.iloc[-1]) / mult
        if not pa or not (0.4 <= pa / pf <= 2.5):
            continue
        B = np.load(f); bt = B['t'].astype(np.int64); bd = B['d']; bt = bt // 3600 if bt.max() > 1e7 else bt
        dep = pd.Series(bd[:, 3] + bd[:, 8], index=bt)             # накопичена глибина на -2% і +2%
        dep = dep[~dep.index.duplicated()]
        days, fin, fout = A.daily(tok)
        if len(days) < 60:
            continue
        idx = D.index.values; c, h, l, qv, oi = D.c.values, D.h.values, D.l.values, D.qv.values, D.oi.values; pos = {int(x): i for i, x in enumerate(idx)}; tot = fin + fout; last = -99
        for j in range(44, len(days)):
            d = int(days[j]); i = pos.get((d + 1) * 24)
            if i is None or i < 96 or i + 168 >= len(c) or days[j] - days[j - 30] != 30:
                continue
            if np.nansum(qv[i - 24:i]) < 5e6 or abs(c[i - 1] / c[i - 73] - 1) >= 0.15:
                continue
            med = np.median(tot[j - 30:j])
            if not (tot[j] >= 10 * max(med, 1) and tot[j] >= 1e6 and d - last >= 14):
                continue
            dp = dep.reindex(range(int(idx[i]) - 24, int(idx[i]))).mean()
            if not np.isfinite(dp) or dp <= 0:
                continue
            last = d; p0 = c[i - 1]; rows.append((sym, d, np.nanmax(h[i:i + 168]) / p0 - 1, np.nanmin(l[i:i + 168]) / p0 - 1, c[i + 167] / p0 - 1, oi[i - 1] * p0, dp, tot[j] / dp, fin[j] - fout[j]))
    N = pd.DataFrame(rows, columns=['s', 'd', 'up', 'dn', 'r7', 'oiusd', 'depth', 'ratio', 'net'])
    print('подій із даними стакана: {} | глибина ±2%: медіана ${:.0f} тис., нижня третина < ${:.0f} тис. | OI < $11 млн: {}'.format(len(N), N.depth.median() / 1e3, N.depth.quantile(1 / 3) / 1e3, int((N.oiusd < 11e6).sum())))

    def show(nm, Z):
        if len(Z) < 40:
            print('{:<50} n={:4d} (замало)'.format(nm, len(Z))); return
        print('{:<50} n={:4d} | вгору на 30%+: {:4.1f}%, вниз на 30%+: {:4.1f}%, хоч кудись: {:4.1f}% | середній рух {:+.1f}%, медіана {:+.1f}%'.format(
            nm, len(Z), (Z.up >= 0.3).mean() * 100, (Z.dn <= -0.3).mean() * 100, ((Z.up >= 0.3) | (Z.dn <= -0.3)).mean() * 100, Z.r7.mean() * 100, Z.r7.median() * 100))
    thin = N.depth <= N.depth.quantile(1 / 3); small = N.oiusd < 11e6; big = N.ratio >= N.ratio.quantile(2 / 3)
    for nm, q in (('усі сплески (з даними стакана)', N.s == N.s), ('малий OI', small), ('великий OI', ~small), ('тонкий стакан', thin), ('товстий стакан', ~thin), ('малий OI + тонкий стакан', small & thin), ('решта', ~(small & thin)),
                  ('потік великий проти стакана', big), ('малий OI + тонкий стакан + великий потік', small & thin & big), ('малий OI + тонкий стакан, чистий відплив з бірж', small & thin & (N.net < 0)), ('малий OI + тонкий стакан, чистий приплив', small & thin & (N.net > 0))):
        show(nm, N[q])


if __name__ == '__main__':
    main()
