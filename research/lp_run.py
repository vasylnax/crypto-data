"""LP (HYPOTHESES.md 11.12.2026): тривалість сигналу L1. Потрібні /tmp/ws2/h*.npz і /tmp/ws2/l1_cand.pkl (результат кожної години сигналу, /tmp/rr/slots.py)."""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
import st_lib as S, l1a_run as A


def main():
    C = pd.read_pickle('/tmp/ws2/l1_cand.pkl').sort_values(['ci', 't']).reset_index(drop=True); ci, t = C.ci.values, C.t.values; n = len(C)
    p24 = np.zeros(n, np.int32); p72 = np.zeros(n, np.int32); lo = 0; lo2 = 0
    for k in range(n):                                             # сигнальні години тієї ж монети у вікні (t-72, t-1]
        while ci[lo] != ci[k] or t[lo] < t[k] - 72:
            lo += 1
        while ci[lo2] != ci[k] or t[lo2] < t[k] - 24:
            lo2 += 1
        p72[k] = k - lo; p24[k] = k - lo2
    C['p24'] = p24; C['p72'] = p72
    print('годин сигналу %d; середній результат однієї години сигналу (вага = тривалість): %+.2f%%; перших годин епізоду (p72 = 0): %d, %+.2f%%' % (n, C.r.mean() * 100, (C.p72 == 0).sum(), C.r[C.p72 == 0].mean() * 100))
    print('за тривалістю (усі години сигналу): ' + ' | '.join('%s: %d год %+.1f%%' % (lab, m.sum(), C.r[m].mean() * 100) for lab, m in (('p72 0–6', C.p72 <= 6), ('7–24', (C.p72 > 6) & (C.p72 <= 24)), ('25–48', (C.p72 > 24) & (C.p72 <= 48)), ('49–66', (C.p72 > 48) & (C.p72 <= 66)), ('67–72', C.p72 > 66))))

    def ev(m):
        idx = np.flatnonzero(m); return C.iloc[S.dedup_rows(ci, t, idx, 168)]
    base = ev(np.ones(n, bool)); fb = {k: base.r[base.per == k].mean() for k in (2, 4, 5)}; nb = base.r[base.per.isin(A.NEWP)].mean(); w5b = base.r.sort_values().iloc[:-5].mean()
    print('\n%-22s %5s %8s %8s | %7s %7s %7s | %13s | %s' % ('варіант', 'угод', 'на угоду', 'без 5', 'П1', 'П2', 'П3', 'нові U (угод)', 'зараховано?'))
    V = [('база L1', np.ones(n, bool)), ('pers24 >= 12', C.p24 >= 12), ('pers24 >= 20', C.p24 >= 20), ('pers72 >= 24', C.p72 >= 24), ('pers72 >= 48', C.p72 >= 48), ('pers72 >= 60', C.p72 >= 60), ('свіжий: pers72 <= 6', C.p72 <= 6)]
    keep = {}
    for nm, m in V:
        E = ev(m.values if hasattr(m, 'values') else m); f = {k: E.r[E.per == k].mean() for k in (2, 4, 5)}; nw = E[E.per.isin(A.NEWP)]; w5 = E.r.sort_values().iloc[:-5].mean()
        ok = all(f[k] > fb[k] for k in f) and nw.r.mean() > nb and w5 >= w5b and len(E) >= 0.4 * len(base); keep[nm] = E
        print('%-22s %5d %+7.2f%% %+7.2f%% | %+6.1f%% %+6.1f%% %+6.1f%% | %+6.1f%% (%3d) | %s' % (nm, len(E), E.r.mean() * 100, w5 * 100, f[2] * 100, f[4] * 100, f[5] * 100, nw.r.mean() * 100, len(nw), 'база' if nm == 'база L1' else ('ТАК' if ok else 'ні')))
    # портфель із 8 слотами для кожного варіанта
    print('\nПортфель, 8 слотів по $500 (порядок за обсягом; у дужках медіана 20 випадкових порядків):')
    rng = np.random.default_rng(3)

    def sim(Cs, slots=8):
        opn = {}; last = {}; tr = []
        for tt, c_, per, r, tx in zip(Cs.t.values, Cs.ci.values, Cs.per.values, Cs.r.values, Cs.tx.values):
            for k in [k for k, v in opn.items() if v <= tt]:
                del opn[k]
            if c_ in opn or tt < last.get(c_, -10 ** 9) + 168 or len(opn) >= slots:
                continue
            opn[c_] = tx; last[c_] = tt; tr.append((tt, per, r, tx))
        return pd.DataFrame(tr, columns=['t', 'per', 'r', 'tx'])
    for nm, m in V:
        Cs = C[m.values if hasattr(m, 'values') else m]; T = sim(Cs.sort_values(['t', 'lqv'], ascending=[True, False])); nw = T[T.per.isin(A.NEWP)]
        md = [sim(Cs.assign(u=rng.random(len(Cs))).sort_values(['t', 'u'])).r.mean() for _ in range(20)]
        E = T.sort_values('tx'); eq = (E.r * 500).cumsum().values; dd = (np.maximum.accumulate(eq) - eq).max()
        print('  %-22s %4d угод %+6.2f%% на угоду (%+.2f%%) | нові вікна %3d: %+6.2f%% | разом $%+.0f, просадка $%.0f' % (nm, len(T), T.r.mean() * 100, np.median(md) * 100, len(nw), nw.r.mean() * 100 if len(nw) else np.nan, eq[-1], dd))


if __name__ == '__main__':
    main()
