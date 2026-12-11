"""FW (HYPOTHESES.md 11.12.2026): різкий хвилинний провал >= 8% за три хвилини — що далі. Дані: bt-piwb (06–11.2026) → /tmp/piwb, bt-piwa (12.2025–05.2026) → /tmp/piwa."""
import glob
import numpy as np, pandas as pd

COST = 0.0012; T_TEST = int(pd.Timestamp('2026-10-01').timestamp() // 60); HZ = ('f15', 'f60', 'f240', 'f1440', 'f4320'); NM = {'f15': '15 хв', 'f60': '1 год', 'f240': '4 год', 'f1440': '1 доба', 'f4320': '3 доби'}


def tday(v, day):
    g = pd.DataFrame({'v': v - v.mean(), 'd': day}).groupby('d').v.sum().values
    return v.mean() / max(np.sqrt((g ** 2).sum()) / len(v), 1e-12)


def load(tag):
    E = pd.concat(pd.read_csv(f) for f in sorted(glob.glob('/tmp/pi%s/wk_*.csv' % tag))).reset_index(drop=True); E['day'] = E.t // 1440; return E


def prep(E, per):
    C = E[E.kind == 'C']; ctl = C.groupby(['s', per])[list(HZ)].mean(); ev = E[E.kind == 'W'].copy(); ix = pd.MultiIndex.from_arrays([ev.s, ev[per]])
    for h in HZ:
        ev['x' + h] = ev[h].values - ctl[h].reindex(ix).values
    ev['cell'] = np.where(ev.rec >= 0.5, 'голка (відкупили >= 50%)', 'залишилась унизу') + np.where(ev.pre60 >= 0.05, ', після пампу', ', без пампу'); return ev, C


def main():
    B = load('wb'); B['te'] = B.t >= T_TEST; A = load('wa'); A['te'] = False; ev, C = prep(B, 'te'); eva, Ca = prep(A, 'te')
    print('подій 06–11.2026: %d (навчання %d, перевірка %d), монет %d, днів %d; найбільший день %d подій | 12.2025–05.2026: %d подій, найбільший день %d' % (
        len(ev), (~ev.te).sum(), ev.te.sum(), ev.s.nunique(), ev.day.nunique(), ev.groupby('day').size().max(), len(eva), eva.groupby('day').size().max()))
    print('глибина провалу: медіана %.1f%%, 90%% %.1f%%; відкуп за 5 хв: медіана %.0f%%' % (ev['drop'].median() * 100, ev['drop'].quantile(.1) * 100, ev.rec.median() * 100))
    print('\n%-42s %-7s | %-32s | %-46s | %-30s | %s' % ('клітинка', 'гориз.', 'навчання 06–09: n, надлишок, t', 'перевірка 10–11: n, надлишок, t, угода після витрат', '12.2025–05.2026: n, надлишок, t', 'критерій')); hits = []
    for cell in sorted(ev.cell.unique()):
        g = ev[ev.cell == cell]; a = g[~g.te]; b = g[g.te]; o = eva[eva.cell == cell]
        for h in HZ:
            xa = a['x' + h].dropna(); xb = b['x' + h].dropna(); xo = o['x' + h].dropna()
            if len(xa) < 20 or len(xb) < 20:
                print('%-42s %-7s | мало подій (%d / %d)' % (cell, NM[h], len(xa), len(xb))); continue
            ma = xa.mean() * 100; ta = tday(xa.values, a.loc[xa.index, 'day'].values); dr = 1 if ma > 0 else -1; mb = xb.mean() * 100; tb = tday(dr * xb.values, b.loc[xb.index, 'day'].values); net = (dr * b.loc[xb.index, h].mean() - COST) * 100
            mo = xo.mean() * 100 if len(xo) else np.nan; to = tday(dr * xo.values, o.loc[xo.index, 'day'].values) if len(xo) > 5 else np.nan; thr = 0.5 if h in ('f15', 'f60') else 1.5
            okA = len(xa) >= 80 and abs(ma) >= thr and abs(ta) >= 3; ok = okA and mb * ma > 0 and net >= 0.3 and tb >= 2
            print('%-42s %-7s | n %4d  %+6.2f%%  t %+5.1f %s | n %4d  %+6.2f%%  t %+5.1f  %+6.2f%%               | n %4d  %+6.2f%%  t %+5.1f     | %s' % (cell, NM[h], len(xa), ma, ta, 'лонг' if dr > 0 else 'шорт', len(xb), mb, tb, net, len(xo), mo, to,
                                                                                                                                         'ЗАРАХОВАНО' if ok else 'навчання так, перевірка ні' if okA else ''))
            if ok:
                hits.append((cell, h))
    print('Зараховано:', hits or 'нічого')
    al = pd.concat([ev, eva]); print('\nОписово, усі %d подій за рік (надлишок над звичайним рухом монети):' % len(al))
    def tab(lab, grp):
        print(' ' + lab)
        for k, g in al.groupby(grp, observed=True):
            print('   %-28s n %4d | ' % (k, len(g)) + ' | '.join('%s %+.2f%% (t %+.1f)' % (NM[h], g['x' + h].mean() * 100, tday(g['x' + h].dropna().values, g.loc[g['x' + h].notna(), 'day'].values)) for h in HZ) +
                  ' | за 3 доби вище рівня до провалу: %.0f%%' % (((1 + g.f4320) * (1 + g.ent) > 1)[g.f4320.notna()].mean() * 100))
    tab('усі разом:', lambda i: 'усі')
    tab('за глибиною:', pd.cut(-al['drop'], [0.08, 0.12, 0.20, 1], labels=['8–12%', '12–20%', '> 20%']))
    tab('за зміною OI під час провалу:', pd.cut(al.doi, [-1, -0.05, 0, 9], labels=['OI впав на 5%+ (лонги вибило)', 'OI впав менше', 'OI виріс']))
    tab('за клітинками:', 'cell')
    tab('як SYN (після пампу, глибина > 12%, відкуп < 50%):', np.where((al.pre60 >= 0.05) & (al['drop'] <= -0.12) & (al.rec < 0.5), 'як SYN', 'інші'))
    print(' контроль: за 3 доби вище за поточну ціну — %.0f%% випадкових хвилин' % ((pd.concat([C, Ca]).f4320 > 0).mean() * 100))


if __name__ == '__main__':
    main()
