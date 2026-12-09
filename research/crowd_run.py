"""Гіпотеза користувача: після обвалу натовп масово в лонгах → шорт. Постановка і критерії — HYPOTHESES.md (09.12.2026). Годинні дані трьох років у /tmp/bth_*."""
import os, sys, glob, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd, bth_lib as L; warnings.filterwarnings('ignore')
DIRS = ('/tmp/bth_y3', '/tmp/bth_y2', '/tmp/bth_local'); COST, SLIP = 0.0025, 0.003


def series(s):
    fs = [L.load('%s/%s.npz' % (d, s)) for d in DIRS if os.path.exists('%s/%s.npz' % (d, s))]
    D = pd.concat(fs); return D[~D.index.duplicated(keep='last')].sort_index()


def short(D, i, stop, tp, hours):
    """Шорт по відкриттю години i; стоп раніше за тейк; фандинг за час утримання. Повертає (результат, годин)."""
    o, h, l, c, fr = D.o.values, D.h.values, D.l.values, D.c.values, D.fr.values; e = o[i]
    if not np.isfinite(e) or e <= 0:
        return np.nan, 0
    for j in range(i, min(i + hours, len(c))):
        if h[j] / e - 1 >= stop:
            return -stop - COST - SLIP + np.nansum(fr[i + 1:j + 1]), j - i
        if l[j] / e - 1 <= -tp:
            return tp - COST + np.nansum(fr[i + 1:j + 1]), j - i
    j = min(i + hours, len(c)) - 1
    return 1 - c[j] / e - COST + np.nansum(fr[i + 1:j + 1]), j - i


def events(D, share_min=0.70, rise_min=0.20, calm=False):
    idx = D.index.values; sh = (D.crowd / (1 + D.crowd)).values; c, h, qv = D.c.values, D.h.values, D.qv.values; out = []; last = -10 ** 9
    for i in np.nonzero(idx % 24 == 23)[0]:                      # кінець доби UTC; вхід — наступна година
        if i < 14 * 24 or i + 2 >= len(c) or idx[i] - idx[i - 14 * 24] != 14 * 24 or i - last < 7 * 24:
            continue
        if np.nansum(qv[i - 23:i + 1]) < 5e6 or not np.isfinite(c[i]):
            continue
        hi = np.nanmax(h[i - 14 * 24:i + 1]); dd = c[i] / hi - 1
        if dd > -0.5:
            continue
        d_sh = np.array([np.nanmean(sh[i - 24 * k - 23:i - 24 * k + 1]) for k in range(14)])   # добові частки, від сьогодні назад
        if not np.isfinite(d_sh[0]):
            continue
        rise = d_sh[0] - np.nanmin(d_sh[1:])
        ok = (d_sh[0] < 0.60 or rise < 0.10) if calm else (d_sh[0] >= share_min and rise >= rise_min)
        if ok:
            out.append((i + 1, dd, d_sh[0], rise)); last = i
    return out


def stat(x, wk):
    x = np.asarray(x, float); ok = np.isfinite(x); x, wk = x[ok], np.asarray(wk)[ok]; n = len(x)
    if n < 2:
        return n, np.nan, np.nan, np.nan
    m = x.mean(); se = np.sqrt(sum(((x[wk == g] - m).sum()) ** 2 for g in np.unique(wk))) / n
    return n, m * 100, se * 100, (x > 0).mean() * 100


def line(nm, R):
    if len(R) < 2:
        return '  %-52s n=%d' % (nm, len(R))
    x = np.array([r[0] for r in R]); t = np.array([r[1] for r in R]); n, m, se, pos = stat(x, t // 168); o = np.argsort(t); hv = [stat(x[q], (t // 168)[q])[1] for q in (o[:n // 2], o[n // 2:])]
    yr = {y: stat(x[(t // 8766) == y], (t // 168)[(t // 8766) == y]) for y in np.unique(t // 8766)}
    return '  %-52s n=%4d  %+.2f%% ± %.2f (t=%+.1f)  плюсових %2.0f%%  | половини %+.2f%% / %+.2f%% | роки: %s' % (
        nm, n, m, se, m / se if se else 0, pos, hv[0], hv[1], ', '.join('%d: %+.1f%% (%d)' % (1970 + y, v[1], v[0]) for y, v in yr.items() if v[0] > 1))


def main():
    syms = sorted({os.path.basename(f)[:-4] for d in DIRS for f in glob.glob(d + '/*USDT.npz')}); R = {k: [] for k in ('A', 'B', 'A75', 'calmA', 'calmB')}; names = []
    for s in syms:
        try:
            D = series(s)
        except Exception:  # noqa: BLE001
            continue
        for key, kw in (('main', {}), ('75', {'share_min': 0.75}), ('calm', {'calm': True})):
            for i, dd, sh, rise in events(D, **kw):
                t = int(D.index[i])
                if key == 'main':
                    R['A'].append((short(D, i, 0.15, 0.30, 168)[0], t)); R['B'].append((short(D, i, 0.08, 0.12, 72)[0], t)); names.append((s, t, dd, sh, rise, R['A'][-1][0]))
                elif key == '75':
                    R['A75'].append((short(D, i, 0.15, 0.30, 168)[0], t))
                else:
                    R['calmA'].append((short(D, i, 0.15, 0.30, 168)[0], t)); R['calmB'].append((short(D, i, 0.08, 0.12, 72)[0], t))
    print('монет', len(syms))
    print('ОСНОВНИЙ ТЕСТ. Зарахування CR-A: середнє >= +1.5%, t >= 2.5, плюс в обох половинах')
    print(line('CR-A обвал + натовп у лонгах: шорт 15/30/7 діб', R['A'])); print(line('CR-B те саме, шорт 8/12/72 год', R['B']))
    print('ОПИСОВО'); print(line('поріг частки лонгів 75% (15/30/7 діб)', R['A75'])); print(line('КОНТРОЛЬ: обвал, але натовп не в лонгах (15/30/7 діб)', R['calmA'])); print(line('КОНТРОЛЬ: те саме, 8/12/72 год', R['calmB']))
    N = pd.DataFrame(names, columns=['s', 't', 'dd', 'share', 'rise', 'p'])
    if len(N):
        print('монет із подіями: %d; приклади користувача:' % N.s.nunique()); print(N[N.s.isin(['AIAUSDT', 'EVAAUSDT', 'MYXUSDT'])].assign(day=lambda q: pd.to_datetime(q.t, unit='h').dt.strftime('%Y-%m-%d')).round(3)[['s', 'day', 'dd', 'share', 'rise', 'p']].to_string(index=False))


if __name__ == '__main__':
    main()
