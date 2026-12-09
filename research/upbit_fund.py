"""Старт торгів на Upbit: результати UP1/UP2 з фандингом (годинні дані трьох років у /tmp/bth_*), виходи, роки, стійкість до параметрів, перевірка UP3 на заглядання вперед."""
import sys, os; sys.path.insert(0, 'research')
import numpy as np, upbit_run as U, bth_lib as L, collections, warnings; warnings.filterwarnings('ignore')
Z = U.load(); q = Z['exch'] == 'upbit'; K = Z['k'][q]; t = Z['t'][q]; sym = Z['sym'][q]; tk = Z['ticker'][q]; PRE = 720
def trade2(K, i0, d, tp, sl, n):
    e = K[i0, 0]; last = e; kk = i0
    if not np.isfinite(e): return np.nan, i0, 'немає ціни'
    for k in range(i0, min(i0 + n, len(K))):
        o, h, l, c = K[k, :4]
        if not np.isfinite(c): continue
        last = c; kk = k; bad, good = (l, h) if d > 0 else (h, l)
        if d * (bad / e - 1) <= -sl: return -sl - U.COST - U.SLIP, k, 'стоп'
        if tp and d * (good / e - 1) >= tp: return tp - U.COST, k, 'тейк'
    return d * (last / e - 1) - U.COST, kk, 'час'
_C = {}
def hourly(s):
    if s not in _C:
        fs = [L.load('%s/%s.npz' % (d, s)) for d in ('/tmp/bth_y3', '/tmp/bth_y2', '/tmp/bth_local') if os.path.exists('%s/%s.npz' % (d, s))]
        if not fs: _C[s] = None
        else:
            import pandas as pd; D = pd.concat(fs); _C[s] = D[~D.index.duplicated(keep='last')].sort_index()
    return _C[s]
for nm, off in (('UP1 шорт через 5 хв', 5), ('UP2 шорт через 60 хв', 60)):
    res = []; why = collections.Counter(); fund = []; have = []
    for k, t0, s in zip(K, t, sym):
        p, ke, w = trade2(k, PRE + off, -1, 0.15, 0.15, 1440); why[w] += 1
        H = hourly(s); f = np.nan
        if H is not None and np.isfinite(p):
            h0 = (int(t0) + off) // 60; h1 = (int(t0) + (ke - PRE)) // 60          # години входу і виходу
            seg = H.fr[(H.index > h0) & (H.index <= h1)]
            if len(H.fr[(H.index >= h0 - 1) & (H.index <= h1 + 1)]) > 0: f = float(seg.sum())
        res.append(p); fund.append(f)
    res = np.array(res); fund = np.array(fund); ok = np.isfinite(fund) & np.isfinite(res)
    print(nm, '| виходи:', dict(why))
    print(U.line('  без фандингу, усі', res, t)); print(U.line('  без фандингу, де є дані фандингу', res[ok], t[ok])); print(U.line('  З ФАНДИНГОМ', (res + fund)[ok], t[ok]))
    print('  фандинг шорта за угоду: середній %+.2f%%, медіана %+.2f%%, найгірші %s' % (fund[ok].mean() * 100, np.median(fund[ok]) * 100, np.sort(fund[ok])[:5].round(4).tolist()))
    y = np.array([str(np.datetime64(int(x), 'm').astype('datetime64[Y]')) for x in t])
    for yy in sorted(set(y)): print(U.line('  рік %s (з фандингом)' % yy, (res + fund)[ok & (y == yy)], t[ok & (y == yy)]))
    if off == 5:
        x = (res + fund)[ok]; srt = np.sort(x); print('  без 5 найкращих угод: %+.2f%%; найгірші 5: %s' % (srt[:-5].mean() * 100, (srt[:5] * 100).round(1).tolist()))
        d = np.array([np.datetime64(int(x), 'm').astype('datetime64[D]') for x in t]); print('  подій в один день із іншою: %d із %d' % (sum(1 for a in d if (d == a).sum() > 1), len(d)))
# UP3 лише там, де стрибок-оголошення був раніше ніж за 90 хв до старту (час старту вже публічний)
j3 = np.array([np.nanargmax(k[3:PRE, 3] / k[:PRE - 3, 3] - 1) + 3 for k in K]); jump = np.array([k[j, 3] / k[j - 3, 3] - 1 for k, j in zip(K, j3)])
x3 = np.array([U.trade(k, PRE - 60, 1, 0, 0.10, 60) for k in K]); early = (jump >= 0.05) & (PRE - j3 > 90); late = (jump >= 0.05) & (PRE - j3 <= 90)
print('UP3 лонг за 60 хв до старту:'); print(U.line('  оголошення раніше ніж за 90 хв до старту', x3[early], t[early])); print(U.line('  оголошення в останні 90 хв (вхід був би ДО оголошення)', x3[late], t[late])); print(U.line('  без явного стрибка', x3[jump < 0.05], t[jump < 0.05]))
print('\nОПИСОВО: стійкість до параметрів (з фандингом)')
def run(off, tp, sl, n, mask=None):
    out = []
    for k, t0, s in zip(K, t, sym):
        p, ke, w = trade2(k, PRE + off, -1, tp, sl, n); H = hourly(s); f = np.nan
        if H is not None and np.isfinite(p):
            h0 = (int(t0) + off) // 60; h1 = (int(t0) + (ke - PRE)) // 60; f = float(H.fr[(H.index > h0) & (H.index <= h1)].sum())
        out.append(p + f)
    return np.array(out)
for off in (5, 60, 240):
    for tp, sl, n, nm in ((0.10, 0.10, 1440, '10/10, 24 год'), (0.15, 0.15, 1440, '15/15, 24 год'), (0.20, 0.20, 1440, '20/20, 24 год'), (0.15, 0.15, 4300, '15/15, 72 год'), (0.12, 0.08, 4300, '12/8, 72 год (як у бота)')):
        x = run(off, tp, sl, n); print(U.line('вхід +%d хв, тейк/стоп %s' % (off, nm), x, t))
run12 = K[:, PRE - 1, 3] / K[:, 0, 0] - 1; x = run(5, 0.15, 0.15, 1440)
print(U.line('UP1, якщо за 12 год до старту ріст >= 10%', x[run12 >= 0.10], t[run12 >= 0.10])); print(U.line('UP1, якщо ріст менший', x[run12 < 0.10], t[run12 < 0.10]))
qv = np.nansum(K[:, PRE - 720:PRE, 4], 1); print('обсяг ф\'ючерса Binance за 12 год до старту: медіана $%.0f млн, 10-й перцентиль $%.0f млн' % (np.median(qv) / 1e6, np.percentile(qv, 10) / 1e6))
last = np.argsort(t)[-8:]; print('останні події:', [(tk[i], str(np.datetime64(int(t[i]), 'm')), '%+.1f%%' % (x[i] * 100)) for i in last])
