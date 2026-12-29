"""UPC (HYPOTHESES.md 29.12.2026): лістинг Upbit, коли натовп у шортах — лонг / шорт ф'ючерса Binance від старту торгів. ST_SUP=cg3 python3 research/upc_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np
import st_lib as S, upbit_run as U

PRE = U.PRE


def st(x):
    x = np.asarray(x, float); x = x[np.isfinite(x)]; n = len(x)
    return (n, x.mean() * 100, x.std(ddof=1) / np.sqrt(n) * 100, (x > 0).mean() * 100, np.median(x) * 100) if n > 2 else (n, np.nan, np.nan, np.nan, np.nan)


def row(lab, x, tt):
    n, m, se, pos, med = st(x); x = np.asarray(x); o = np.argsort(tt); h = [st(x[o[:len(o) // 2]])[1], st(x[o[len(o) // 2:]])[1]]
    return '%-34s n=%3d  %+6.2f%% ± %.2f (t=%+.1f)  медіана %+6.2f%%  плюсових %2.0f%%  | половини %+.2f%% / %+.2f%%' % (lab, n, m, se, m / se if se else np.nan, med, pos, h[0], h[1]), (m, se, min(h))


def main():
    Z = U.load(); q = Z['exch'] == 'upbit'; K = Z['k'][q]; tm = Z['t'][q]; sym = Z['sym'][q]; R = []
    for i in range(len(K)):
        d = S.load_st(str(sym[i]))
        if d is None:
            continue
        h = int(tm[i]) // 60 - 1
        if h not in d.index or h - 72 not in d.index:
            continue
        cr = d.crowd.get(h, np.nan); c0 = d.c.get(h, np.nan); c72 = d.c.get(h - 72, np.nan)
        if not (np.isfinite(cr) and np.isfinite(c0) and np.isfinite(c72)):
            continue
        k = K[i]
        R.append((int(tm[i]), str(sym[i]), cr, d.toppos.get(h, np.nan), c0 / c72 - 1, U.trade(k, PRE, -1, .15, .15, 1440), U.trade(k, PRE, 1, .30, .15, 1440), U.trade(k, PRE, 1, 0, .20, 4320)))
    tt = np.array([r[0] for r in R]); cr = np.array([r[2] for r in R]); r72 = np.array([r[4] for r in R]); Sx, LA, LB = (np.array([r[j] for r in R]) for j in (5, 6, 7)); nm = [r[1] for r in R]
    print('подій Upbit %d, з даними натовпу %d | crowd: медіана %.2f, третини %.2f / %.2f | r72: третини %+.0f%% / %+.0f%%' % (len(K), len(R), np.median(cr), *np.percentile(cr, [33.3, 66.7]), *(np.percentile(r72, [33.3, 66.7]) * 100)))
    q1, q2 = np.percentile(cr, [33.3, 66.7]); lo = cr <= q1; hi = cr > q2; p1, p2 = np.percentile(r72, [33.3, 66.7]); hot = r72 > p2
    G = [('усі події', np.ones(len(R), bool)), ('crowd нижня третина (у шортах)', lo), ('crowd середня третина', ~lo & ~hi), ('crowd верхня третина (у лонгах)', hi), ('crowd <= 0.67 (>= 60% у шорті)', cr <= .67),
         ('r72 верхня третина (розігнана)', hot), ('r72 нижня третина', r72 <= p1), ('crowd низький і r72 високий', lo & hot)]
    for lab2, x in (('S шорт 15/15/24 год (паперовий UP)', Sx), ('LA лонг: стоп 15 / тейк 30 / 24 год', LA), ('LB лонг: стоп 20 / без тейка / 72 год', LB)):
        print('\n' + lab2); res = {}
        for lab, g in G:
            if g.sum() < 4:
                print('  %-34s n=%d — замало' % (lab, g.sum())); continue
            s, res[lab] = row(lab, x[g], tt[g]); print('  ' + s)
        if lab2[0] == 'L':
            m, se, hmin = res['crowd нижня третина (у шортах)']; print('  → основна гіпотеза: %s' % ('ЗАРАХОВАНО' if (m >= 1.0 and m / se >= 2.5 and hmin > 0) else 'не зараховано'))
        else:
            a = x[lo]; b = x[~lo]; a = a[np.isfinite(a)]; b = b[np.isfinite(b)]; dlt = a.mean() - b.mean(); se = np.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
            print('  → шорт у нижній третині crowd проти решти: різниця %+.2f в.п. ± %.2f (t=%+.1f) → %s' % (dlt * 100, se * 100, dlt / se, 'гірший (t <= -2)' if dlt / se <= -2 else 'різниці не доведено'))
    o = np.argsort(tt); s = Sx[o]; prev = np.array([np.nanmean(s[i - 3:i]) for i in range(3, len(s))]); cur = s[3:]; g = np.isfinite(prev) & np.isfinite(cur)
    print('\nсерія: кореляція результату шорту з середнім трьох попередніх: %+.2f (n=%d); після трьох плюсових поспіль: %+.2f%% (n=%d), інакше %+.2f%% (n=%d)' % (
        np.corrcoef(prev[g], cur[g])[0, 1], g.sum(), np.nanmean(cur[np.array([np.all(s[i - 3:i] > 0) for i in range(3, len(s))])]) * 100, sum(np.all(s[i - 3:i] > 0) for i in range(3, len(s))),
        np.nanmean(cur[~np.array([np.all(s[i - 3:i] > 0) for i in range(3, len(s))])]) * 100, sum(not np.all(s[i - 3:i] > 0) for i in range(3, len(s)))))
    big = LB >= .5; print('лонг LB >= +50%%: %d подій із %d (%.0f%%): %s' % (big.sum(), len(R), big.mean() * 100, ', '.join('%s %+.0f%% (crowd %.2f, r72 %+.0f%%)' % (nm[i].replace('USDT', ''), LB[i] * 100, cr[i], r72[i] * 100) for i in np.flatnonzero(big))))
    print('   серед них у нижній третині crowd: %d із %d; у верхній третині r72: %d' % ((big & lo).sum(), big.sum(), (big & hot).sum()))


if __name__ == '__main__':
    main()
