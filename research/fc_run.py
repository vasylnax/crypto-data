"""FC і FC2 (HYPOTHESES.md 11.12.2026): зайти перед великим фандингом, отримати його і вийти. Годинні дані.
FC відбирає за ставкою самої виплати (входи раніше ніж «прямо перед» — підглядання); FC2 (FC_PREV=1) — за ПОПЕРЕДНЬОЮ виплатою, без підглядання.
ST_SUP=cg3 [FC_PREV=1] python3 research/fc_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S

PREV = os.environ.get('FC_PREV') == '1'; COST = 0.0012; ENT = (0, 1, 4) if PREV else (0, 1, 4, 8); EXT = (1, 4, 8); BK = [(0.003, 0.005, '0.3–0.5%'), (0.005, 0.01, '0.5–1%'), (0.01, 9, '>= 1%')]


def tday(v, t):
    g = pd.DataFrame({'v': v - v.mean(), 'd': t // 24}).groupby('d').v.sum().values
    return v.mean() / max(np.sqrt((g ** 2).sum()) / len(v), 1e-12)


def main():
    rows = []
    for s in S.all_names():
        df = S.load_st(s); df = df.loc[:df.c.last_valid_index()]; c = df.c.values; fr = np.nan_to_num(df.fr.values); P = np.cumsum(fr); t0 = int(df.index[0]); n = len(c)
        pay = np.flatnonzero(fr != 0); prev = {int(pay[i]): int(pay[i - 1]) for i in range(1, len(pay))}
        for h in (pay if PREV else np.flatnonzero(np.abs(fr) >= 0.003)):
            h = int(h)
            if h < 10 or h + 9 >= n:
                continue
            key = fr[prev[h]] if PREV and h in prev else fr[h] if not PREV else 0.0           # FC2: ставка попередньої виплати (відома заздалегідь)
            if abs(key) < 0.003:
                continue
            side = 1 if key < 0 else -1; rec = [s, t0 + h, key, side]
            for e in ENT:
                ie = h - 1 - e                                             # закриття цієї години — ціна входу (e годин до моменту перед виплатою)
                if PREV and ie < prev[h]:                                  # не раніше попередньої виплати
                    rec += [np.nan, np.nan] * len(EXT); continue
                for x in EXT:
                    ix = h - 1 + x                                         # закриття через x годин після виплати
                    if not (c[ie] > 0 and c[ix] > 0):
                        rec += [np.nan, np.nan]; continue
                    px = side * (c[ix] / c[ie] - 1); fund = -side * (P[ix] - P[ie]); rec += [px, px + fund - COST]
            rows.append(rec)
    cols = ['s', 't', 'fr', 'side'] + [q for e in ENT for x in EXT for q in ('p%d_%d' % (e, x), 'r%d_%d' % (e, x))]; E = pd.DataFrame(rows, columns=cols); E['te'] = E.t >= S.T_L; E['a'] = E.fr.abs(); E.to_pickle('/tmp/ws3/fc%s_ev.pkl' % ('2' if PREV else ''))
    N = E[E.fr < 0]; print('виплат із |ставкою| >= 0.3%%: %d (відʼємних %d, додатних %d); монет %d' % (len(E), len(N), (E.fr > 0).sum(), E.s.nunique())); hits = {}
    for lo, hi, nm in BK:
        g = N[(N.a >= lo) & (N.a < hi)]; print('\nСтавка %s (відʼємна, лонг отримує): %d виплат (навчання %d, останній рік %d), середня ставка %.2f%%' % (nm, len(g), (~g.te).sum(), g.te.sum(), g.a.mean() * 100))
        print('  %-26s | %-44s | %-44s | %s' % ('вхід → вихід', 'навчання: сама ціна / разом з фандингом (t)', 'останній рік: сама ціна / разом (t)', 'критерій'))
        for e in ENT:
            for x in EXT:
                k = 'r%d_%d' % (e, x); pk = 'p%d_%d' % (e, x); q = g.dropna(subset=[k]).sort_values('t'); keep = []; busy = {}
                for i, (s_, t_) in enumerate(zip(q.s.values, q.t.values)):  # по монеті — не раніше виходу з попередньої
                    if t_ - 1 - e >= busy.get(s_, -10 ** 9):
                        keep.append(i); busy[s_] = t_ - 1 + x
                q = q.iloc[keep]; a, b = q[~q.te], q[q.te]
                if len(a) < 50 or len(b) < 50:
                    continue
                ta = tday(a[k].values, a.t.values); tb = tday(b[k].values, b.t.values); ok = len(q) >= 300 and a[k].mean() >= .0015 and ta >= 3 and b[k].mean() >= .0015 and tb >= 2; hits[(nm, e, x)] = ok
                print('  %-26s | n %4d  %+6.2f%% / %+6.2f%% (t %+5.1f)            | n %4d  %+6.2f%% / %+6.2f%% (t %+5.1f)            | %s' % (
                    ('прямо перед' if e == 0 else 'за %d год до' % e) + ' → через %d год' % x, len(a), a[pk].mean() * 100, a[k].mean() * 100, ta, len(b), b[pk].mean() * 100, b[k].mean() * 100, tb, 'так' if ok else ''))
    good = [k for k, v in hits.items() if v and any(hits.get((k[0], e2, x2)) for e2, x2 in ((ENT[max(ENT.index(k[1]) - 1, 0)], k[2]), (ENT[min(ENT.index(k[1]) + 1, len(ENT) - 1)], k[2]), (k[1], EXT[max(EXT.index(k[2]) - 1, 0)]), (k[1], EXT[min(EXT.index(k[2]) + 1, len(EXT) - 1)])) if (e2, x2) != (k[1], k[2]))]
    print('\nЗараховано (із сусідом):', good or 'нічого', '| пройшли самі:', [k for k, v in hits.items() if v])
    Pp = E[E.fr > 0]; print('Додатні ставки (шорт отримує), описово: %d виплат; прямо перед → через 1 год: сама ціна %+.2f%%, разом %+.2f%%' % (len(Pp), Pp.p0_1.mean() * 100, Pp.r0_1.mean() * 100))


if __name__ == '__main__':
    assert S.CG3; main()
