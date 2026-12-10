"""UP: вихід при дорогому фандингу (F1, F2; F3 описово). Постановка — HYPOTHESES.md (10.12.2026). Дані: bt-up, /tmp/bth_*."""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, upbit_run as U, bithumb_run as BR
PRE = 720


def trade(k, t0, s, off, rule=None, tp=0.15, sl=0.15, n=1440):
    """Шорт через off хв після старту; rule: None | ('F1', поріг) | ('F2', сума) | ('F3', поріг). Повертає (результат з фандингом, вид виходу) або (nan, None)."""
    H = BR.hourly(s)
    if H is None:
        return np.nan, None
    fr = H.fr; i0 = PRE + off; e = k[i0, 0]
    if not np.isfinite(e):
        return np.nan, None
    base = t0 - PRE                                                   # абсолютна хвилина k[0]
    sett = {int(h * 60 - base): float(v) for h, v in fr.items() if v != 0 and i0 < h * 60 - base <= i0 + n}   # хвилина виплати → ставка
    paid = 0.0; last = e; kind = 'час'
    for j in range(i0, min(i0 + n, len(k))):
        if j in sett and j > i0:
            r = sett[j]
            if rule and rule[0] == 'F3' and r <= -rule[1]:
                return 1 - k[j, 0] / e - U.COST + paid, 'F3'          # вийти на відкритті хвилини виплати, не сплативши її (оптимістично)
            paid += r
            if rule and ((rule[0] == 'F1' and r <= -rule[1]) or (rule[0] == 'F2' and -paid >= rule[1])):
                return 1 - k[j, 0] / e - U.COST + paid, rule[0]
        o, h, l, c = k[j, :4]
        if not np.isfinite(c):
            continue
        last = c
        if h / e - 1 >= sl:
            return -sl - U.COST - U.SLIP + paid, 'стоп'
        if l / e - 1 <= -tp:
            return tp - U.COST + paid, 'тейк'
    return 1 - last / e - U.COST + paid, kind


def main():
    Z = U.load(); q = Z['exch'] == 'upbit'; K, t, sym = Z['k'][q], Z['t'][q], Z['sym'][q]; o = np.argsort(t); half = np.zeros(len(t), bool); half[o[len(o) // 2:]] = True
    for off, nm in ((5, 'UP1 (вхід через 5 хв)'), (60, 'UP2 (через 60 хв)')):
        b = np.array([trade(k, tt, s, off)[0] for k, tt, s in zip(K, t, sym)]); ok = np.isfinite(b)
        print('%s: база з фандингом %+.2f%% (n=%d)' % (nm, np.nanmean(b) * 100, ok.sum()))
        for rule in (('F1', 0.005), ('F2', 0.015), ('F3', 0.005)):
            R = [trade(k, tt, s, off, rule) for k, tt, s in zip(K, t, sym)]; x = np.array([r[0] for r in R]); d = (x - b)[ok]; se = d.std(ddof=1) / np.sqrt(len(d))
            fired = sum(1 for r in R if r[1] == rule[0])
            h1, h2 = (x - b)[ok & ~half].mean(), (x - b)[ok & half].mean()
            tag = '' if rule[0] == 'F3' else (' → ЗАРАХОВАНО' if d.mean() >= 0.005 and d.mean() / se >= 2 and h1 > 0 and h2 > 0 else ' → не зараховано')
            print('  %s: %+.2f%% на угоду; різниця з базою %+.2f в.п. ± %.2f (t=%+.1f); половини %+.2f / %+.2f; спрацювало %d разів; найгірша угода %.1f%% (база %.1f%%)%s' % (
                rule[0], np.nanmean(x) * 100, d.mean() * 100, se * 100, d.mean() / se if se else 0, h1 * 100, h2 * 100, fired, np.nanmin(x) * 100, np.nanmin(b) * 100, tag))


if __name__ == '__main__':
    main()
