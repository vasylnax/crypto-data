"""LQA (HYPOTHESES.md 11.12.2026): асиметрія ліквідацій за добу → рух далі. Дані: bt-liqagg (agg.csv.gz → /tmp/liqagg), ціни — зшиті годинні ряди. ST_SUP=cg3 python3 research/lqa_run.py"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
import st_lib as S

HZ = (4, 24, 72)


def tclu(v, day):
    g = pd.DataFrame({'v': v - v.mean(), 'd': day}).groupby('d').v.sum().values
    return v.mean() / max(np.sqrt((g ** 2).sum()) / len(v), 1e-12)


def build():
    A = pd.read_csv('/tmp/liqagg/agg.csv.gz'); D = A.groupby(['day', 's'])[['long_usd', 'short_usd']].sum().reset_index(); names = set(S.all_names()); allr = []
    days = sorted(D.day.unique()); h0 = {d: int(pd.Timestamp(d).timestamp() // 3600) + 24 for d in days}          # 00:00 UTC наступної доби
    for s in sorted(names):
        df = S.load_st(s); c = df.c; qv = df.qv if 'qv' in df else df.v * df.c
        for d in days:
            t = h0[d]
            if t - 25 not in c.index or not (c.get(t - 1, np.nan) > 0):
                continue
            e = c[t - 1]; f = [c.get(t - 1 + h, np.nan) / e - 1 for h in HZ]; allr.append((d, s) + tuple(f) + (e / c[t - 25] - 1, float(qv.loc[t - 24:t - 1].sum())))
    R = pd.DataFrame(allr, columns=['day', 's'] + ['f%d' % h for h in HZ] + ['r24', 'qv'])
    for h in HZ:
        R['x%d' % h] = R['f%d' % h] - R.groupby('day')['f%d' % h].transform('mean')
    M = R.merge(D, on=['day', 's'], how='left').fillna({'long_usd': 0.0, 'short_usd': 0.0}); M['tot'] = M.long_usd + M.short_usd; M['a'] = (M.long_usd - M.short_usd) / M.tot.where(M.tot > 0); return M, len(days)


def line(lab, g, side, hyp=True):
    out = '  %-44s n %4d (днів %2d) | ' % (lab, len(g), g.day.nunique())
    for h in HZ:
        x = g['x%d' % h].dropna(); out += '%d год: %+.2f%% (t %+.1f) | ' % (h, x.mean() * 100, tclu(x.values, g.loc[x.index, 'day'].values) if len(x) > 5 else np.nan)
    return out


def main():
    M, nd = build(); E = M[M.tot >= 1e5].copy(); days = sorted(E.day.unique()); half = days[len(days) // 2]
    print('днів %d (%s … %s); монето-днів з цінами %d; з ліквідаціями >= $100 тис.: %d; медіана суми $%.0f тис.; частка лонгів — медіана %.0f%%' % (nd, days[0], days[-1], len(M), len(E), E.tot.median() / 1e3, (E.long_usd / E.tot).median() * 100))
    print('розподіл асиметрії: побрили лонги (a >= 0.8) %d | 0.5…0.8 %d | обидві (|a| < 0.5) %d | −0.8…−0.5 %d | побрили шорти (a <= −0.8) %d' % ((E.a >= .8).sum(), ((E.a >= .5) & (E.a < .8)).sum(), (E.a.abs() < .5).sum(), ((E.a <= -.5) & (E.a > -.8)).sum(), (E.a <= -.8).sum()))
    print('\nНадлишок над середнім рухом усіх монет у той самий момент (t — з групуванням за днями):'); hits = []
    for lab, m, side in (('побрили лонги (a >= 0.8) → гіпотеза: вгору', E.a >= .8, 1), ('побрили шорти (a <= −0.8) → гіпотеза: вниз', E.a <= -.8, -1)):
        g = E[m]; print(line(lab, g, side))
        for h in HZ:
            x = g['x%d' % h].dropna(); v = side * x.values; d = g.loc[x.index, 'day']; t = tclu(v, d.values); a1 = v[(d < half).values].mean(); a2 = v[(d >= half).values].mean(); thr = 0.003 if h == 4 else 0.005
            ok = len(x) >= 150 and v.mean() >= thr and t >= 2.5 and a1 > 0 and a2 > 0
            print('      %d год у бік гіпотези: %+.2f%% (t %+.1f); половини днів %+.2f%% / %+.2f%% → %s' % (h, v.mean() * 100, t, a1 * 100, a2 * 100, 'ЗАРАХОВАНО' if ok else 'ні'))
            if ok:
                hits.append((lab, h))
    print(line('порівняння: побрили обидві (|a| < 0.5)', E[E.a.abs() < .5], 1)); print(line('без помітних ліквідацій (< $100 тис.)', M[M.tot < 1e5], 1)); print('Зараховано:', hits or 'нічого')
    print('\nОписово:')
    print(line('поріг 0.6: лонги', E[E.a >= .6], 1)); print(line('поріг 0.6: шорти', E[E.a <= -.6], -1))
    for lab, m in (('монета за добу виросла на 10%+', E.r24 >= .10), ('монета за добу впала на 10%+', E.r24 <= -.10), ('монета за добу в межах ±10%', E.r24.abs() < .10)):
        g = E[m]; print(' ' + lab + ':'); print(line('  побрили лонги (a >= 0.6)', g[g.a >= .6], 1)); print(line('  обидві (|a| < 0.5)', g[g.a.abs() < .5], 1)); print(line('  побрили шорти (a <= −0.6)', g[g.a <= -.6], -1))
    E['rel'] = E.tot / E.qv.where(E.qv > 0); q = E.rel.quantile(2 / 3); g = E[E.rel >= q]; print(' великі ліквідації відносно обігу (верхня третина, >= %.2f%% обігу):' % (q * 100)); print(line('  побрили лонги (a >= 0.8)', g[g.a >= .8], 1)); print(line('  побрили шорти (a <= −0.8)', g[g.a <= -.8], -1))
    E.to_pickle('/tmp/liqagg/lqa.pkl')


if __name__ == '__main__':
    main()
