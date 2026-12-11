"""FC2, хвилинна частина (HYPOTHESES.md 11.12.2026): вхід за хвилину до виплати фандингу, вихід через 1 / 5 / 15 хв. Дані: bt-fcm-0..5 → /tmp/fcm/fcm_*.csv. python3 research/fcm_run.py"""
import glob
import numpy as np, pandas as pd

COST = 0.0012; T_TEST = int(pd.Timestamp('2026-07-01').timestamp() // 3600)


def tday(v, t):
    g = pd.DataFrame({'v': v - v.mean(), 'd': t // 24}).groupby('d').v.sum().values
    return v.mean() / max(np.sqrt((g ** 2).sum()) / len(v), 1e-12)


if __name__ == '__main__':
    E = pd.concat(pd.read_csv(f) for f in sorted(glob.glob('/tmp/fcm/fcm_*.csv'))).reset_index(drop=True); E['te'] = E.t >= T_TEST
    print('подій %d, монет %d (10.2025–06.2026: %d; 07–11.2026: %d); середня попередня ставка %.2f%%, фактична %.2f%%; частка, де фактична теж <= −0.3%%: %.0f%%' % (
        len(E), E.s.nunique(), (~E.te).sum(), E.te.sum(), E.prev.mean() * 100, E.rate.mean() * 100, (E.rate <= -0.003).mean() * 100))
    print('ціна відносно останньої хвилини перед виплатою (середнє): за 60 хв до %+.2f%%, за 15 хв %+.2f%%, за 5 хв %+.2f%% | відкриття першої хвилини після %+.2f%% | через 1 хв %+.2f%%, 2 хв %+.2f%%, 5 хв %+.2f%%, 15 хв %+.2f%%, 60 хв %+.2f%%' % tuple(
        E[k].mean() * 100 for k in ('c-60', 'c-15', 'c-5', 'open0', 'c+1', 'c+2', 'c+5', 'c+15', 'c+60')))
    ok = {}
    for lab, m in (('усі (попередня <= −0.5%)', E.t > 0), ('попередня −0.5…−1%', E.prev > -0.01), ('попередня <= −1%', E.prev <= -0.01), ('попередня <= −2%', E.prev <= -0.02)):
        g = E[m]; print('\n%s: %d подій' % (lab, len(g)))
        for x in (1, 5, 15, 60):
            k = 'c+%d' % x; a, b = g[~g.te], g[g.te]
            if len(a) < 30 or len(b) < 30:
                print('  вихід через %2d хв: мало подій' % x); continue
            ra = a[k] - a.rate - COST; rb = b[k] - b.rate - COST; ta = tday(ra.values, a.t.values); tb = tday(rb.values, b.t.values); hit = ra.mean() >= .0015 and ta >= 3 and rb.mean() >= .0015 and tb >= 2; ok[(lab, x)] = hit
            print('  вихід через %2d хв: ціна %+.2f%% / %+.2f%% | фандинг %+.2f%% / %+.2f%% | разом після витрат %+.2f%% (t %+.1f) / %+.2f%% (t %+.1f) | плюсових %.0f%% / %.0f%%%s' % (
                x, a[k].mean() * 100, b[k].mean() * 100, -a.rate.mean() * 100, -b.rate.mean() * 100, ra.mean() * 100, ta, rb.mean() * 100, tb, (ra > 0).mean() * 100, (rb > 0).mean() * 100, '  ← так' if hit else ''))
    good = [k for k, v in ok.items() if v and any(ok.get((k[0], y)) for y in (1, 5, 15) if y != k[1])]; print('\nЗараховано (два сусідні виходи):', good or 'нічого')
    g = E; print('Описово: зворотний бік — шорт за хвилину до виплати, вихід через 5 хв: ціна %+.2f%%, платить фандинг %+.2f%%, разом після витрат %+.2f%%' % (-g['c+5'].mean() * 100, g.rate.mean() * 100, (-g['c+5'] + g.rate - COST).mean() * 100))
    print('Найгірша перша п\'ятихвилинка (мінімум): медіана %.2f%%, у 10%% випадків нижче %.2f%%' % (g.lo5.median() * 100, g.lo5.quantile(.1) * 100))
