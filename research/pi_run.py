"""PI (HYPOTHESES.md 11.12.2026): стрибки премії та OI за 5 хв → рух ціни далі. Дані: гілки bt-pi-0..3 → /tmp/pi/ev_*.csv. python3 research/pi_run.py"""
import glob
import numpy as np, pandas as pd

T_TEST = int(pd.Timestamp('2026-10-01').timestamp() // 60); HZ = ('f5', 'f15', 'f60', 'f240'); COST = 0.0012


def tday(v, day):
    g = pd.DataFrame({'v': v - v.mean(), 'd': day}).groupby('d').v.sum().values
    return v.mean() / max(np.sqrt((g ** 2).sum()) / len(v), 1e-12)


def main():
    E = pd.concat(pd.read_csv(f) for f in sorted(glob.glob('/tmp/pi/ev_*.csv'))).reset_index(drop=True); E['te'] = E.t >= T_TEST; E['day'] = E.t // 1440
    C = E[E.kind == 'C']; ctl = C.groupby(['s', 'te'])[list(HZ)].mean(); ev = E[E.kind != 'C'].copy()
    print('подій: премія %d, OI %d; контрольних хвилин %d; монет %d; навчання %d подій, перевірка %d' % ((ev.kind == 'P').sum(), (ev.kind == 'O').sum(), len(C), ev.s.nunique(), (~ev.te).sum(), ev.te.sum()))
    ix = pd.MultiIndex.from_arrays([ev.s, ev.te]); 
    for h in HZ:
        ev['x' + h] = ev[h].values - ctl[h].reindex(ix).values
    ev['cell'] = np.where(ev.kind == 'P', 'премія', 'OI') + np.where(ev.d > 0, ' вгору', ' вниз') + np.where(ev.r5 > 0, ', ціна вгору', ', ціна вниз')
    print('%-28s %-5s | %-36s | %-48s | %s' % ('клітинка', 'гориз.', 'навчання: n, надлишок, t', 'перевірка: n, надлишок, t, угода після витрат', 'критерій')); hits = []
    for cell, g in ev.groupby('cell'):
        a = g[~g.te]; b = g[g.te]
        for h in HZ:
            xa = a['x' + h].dropna(); xb = b['x' + h].dropna()
            if len(xa) < 10 or len(xb) < 10:
                continue
            ma = xa.mean() * 100; ta = tday(xa.values, a.loc[xa.index, 'day'].values); dr = 1 if ma > 0 else -1
            mb = xb.mean() * 100; tb = tday(dr * xb.values, b.loc[xb.index, 'day'].values); net = (dr * b.loc[xb.index, h].mean() - COST) * 100
            okA = len(xa) >= 150 and abs(ma) >= 0.30 and abs(ta) >= 3; ok = okA and mb * ma > 0 and net >= 0.15 and tb >= 2
            print('%-28s %-5s | n %5d  %+6.2f%%  t %+5.1f %s | n %5d  %+6.2f%%  t %+5.1f  %s %+6.2f%% | %s' % (cell, h[1:] + ' хв', len(xa), ma, ta, 'лонг' if dr > 0 else 'шорт', len(xb), mb, tb, 'лонг' if dr > 0 else 'шорт', net,
                                                                                                         'ЗАРАХОВАНО' if ok else 'навчання так, перевірка ні' if okA else ''))
            if ok:
                hits.append((cell, h))
    print('Зараховано:', hits or 'нічого')
    # описово: великі рухи після події (|рух за 60 хв| >= 3%) проти контролю
    for k, nm in (('P', 'стрибок премії'), ('O', 'стрибок OI')):
        g = ev[ev.kind == k]; print('%s: частка |рух за 60 хв| >= 3%% — %.1f%% проти %.1f%% у випадкові хвилини; за 240 хв >= 5%% — %.1f%% проти %.1f%%' % (
            nm, (g.f60.abs() >= 0.03).mean() * 100, (C.f60.abs() >= 0.03).mean() * 100, (g.f240.abs() >= 0.05).mean() * 100, (C.f240.abs() >= 0.05).mean() * 100))


if __name__ == '__main__':
    main()
