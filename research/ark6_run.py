"""AK6: сплеск потоків на біржах, коли ціна на дні → лонг (ідея користувача; HYPOTHESES.md 09.12.2026)."""
import os, re, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, crowd_run as C, ark_run as A


def long(D, i, stop, tp, hours):
    o, h, l, c, fr = D.o.values, D.h.values, D.l.values, D.c.values, D.fr.values; e = o[i]
    if not np.isfinite(e) or e <= 0:
        return np.nan
    for j in range(i, min(i + hours, len(c))):
        if l[j] / e - 1 <= -stop:
            return -stop - C.COST - C.SLIP - np.nansum(fr[i + 1:j + 1])
        if h[j] / e - 1 >= tp:
            return tp - C.COST - np.nansum(fr[i + 1:j + 1])
    j = min(i + hours, len(c)) - 1
    return c[j] / e - 1 - C.COST - np.nansum(fr[i + 1:j + 1])


def main():
    T = A.load()['tokens']; ev = []; ct = []; de = []; dc = []
    for sym, tok in T.items():
        try:
            D = C.series(sym)
        except Exception:  # noqa: BLE001
            continue
        mult = float(re.match(r'^(1000000|10000|1000)?', sym).group(1) or 1); pa = tok.get('price') or 0; pf = float(D.c.iloc[-1]) / mult
        if not pa or not (0.4 <= pa / pf <= 2.5):
            continue
        days, fin, fout = A.daily(tok)
        if len(days) < 60:
            continue
        idx = D.index.values; c, h, l, qv = D.c.values, D.h.values, D.l.values, D.qv.values; pos = {int(x): i for i, x in enumerate(idx)}; tot = fin + fout; last = {'e': -99, 'c': -99}
        for j in range(44, len(days)):
            d = int(days[j]); i = pos.get((d + 1) * 24)
            if i is None or i < 60 * 24 or i + 336 >= len(c) or days[j] - days[j - 30] != 30:
                continue
            if np.nansum(qv[i - 24:i]) < 5e6 or abs(c[i - 1] / c[i - 73] - 1) >= 0.15:
                continue
            if not c[i - 1] <= 1.25 * np.nanmin(l[max(i - 90 * 24, 0):i]):
                continue
            p0 = c[i - 1]; t = int(idx[i]); up7 = np.nanmax(h[i:i + 168]) / p0 - 1; up14 = np.nanmax(h[i:i + 336]) / p0 - 1; dn7 = np.nanmin(l[i:i + 168]) / p0 - 1
            med = np.median(tot[j - 30:j])
            if tot[j] >= 10 * max(med, 1) and tot[j] >= 1e6 and d - last['e'] >= 14:
                last['e'] = d; ev.append((long(D, i, 0.15, 0.45, 336), t)); de.append((up7, up14, dn7))
            elif d % 14 == 5 and d - last['c'] >= 14:
                last['c'] = d; ct.append((long(D, i, 0.15, 0.45, 336), t)); dc.append((up7, up14, dn7))
    print('ОСНОВНИЙ ТЕСТ. Зарахування: лонг >= +2.0%, t >= 2.5, обидві половини, краще за контроль на >= 2 в.п., подій >= 40')
    print(C.line('AK6 сплеск потоків на дні → лонг 15/45/14 діб', ev)); print(C.line('контроль: дно без сплеску', ct))
    for nm, Z in (('після сплеску', np.array(de)), ('контроль', np.array(dc))):
        if len(Z):
            print('  %-14s n=%4d | ріст на 30%%+ за 7 діб: %4.1f%% | на 50%%+ за 14 діб: %4.1f%% | падіння на 30%%+ за 7 діб: %4.1f%%' % (nm, len(Z), (Z[:, 0] >= 0.3).mean() * 100, (Z[:, 1] >= 0.5).mean() * 100, (Z[:, 2] <= -0.3).mean() * 100))


if __name__ == '__main__':
    main()
