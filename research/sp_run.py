"""SP (HYPOTHESES.md 11.12.2026): L1 з 8 слотами — поріг OI/кап. і порядок вибору. Потрібні /tmp/ws2/h*.npz, /tmp/ws2/l1_cand.pkl (research/rr_slots.py)."""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
import l1a_run as A

USD = 500.0


def sim(C, slots=8, start=0):
    opn = {}; last = {}; tr = []
    for t, ci, per, r, tx in zip(C.t.values, C.ci.values, C.per.values, C.r.values, C.tx.values):
        if t < start:
            continue
        for k in [k for k, v in opn.items() if v <= t]:
            del opn[k]
        if ci in opn or t < last.get(ci, -10 ** 9) + 168 or len(opn) >= slots:
            continue
        opn[ci] = tx; last[ci] = t; tr.append((t, per, r, tx))
    return pd.DataFrame(tr, columns=['t', 'per', 'r', 'tx'])


def desc(T):
    d = lambda m: T.r[m].sum() * USD
    E = T.sort_values('tx'); eq = (E.r * USD).cumsum().values; dd = (np.maximum.accumulate(eq) - eq).max() if len(eq) else 0
    nw = T.per.isin(A.NEWP)
    return dict(n=len(T), m=T.r.mean() * 100, usd=T.r.sum() * USD, p1=d(T.per == 2), p2=d(T.per == 4), p3=d(T.per == 5), nn=int(nw.sum()), nm=T.r[nw].mean() * 100 if nw.any() else np.nan, nusd=d(nw), dd=dd)


def main():
    C = pd.read_pickle('/tmp/ws2/l1_cand.pkl'); H = A.load()[['ci', 't', 'om']]; C = C.merge(H, on=['ci', 't'], how='left'); rng = np.random.default_rng(11); base = None
    print('%-34s %5s %8s %9s | %7s %7s %7s | %-18s | %7s | %-30s | %s' % ('варіант', 'угод', 'на угоду', 'разом $', 'П1 $', 'П2 $', 'П3 $', 'нові: угод, %, $', 'просадка', '20 випадкових: $ медіана (мін…макс)', 'пропоную?'))
    for th in (0.20, 0.25, 0.30, 0.40, 0.50):
        Cs = C[C.om >= th]
        for lab, order in (('за обсягом', ['t', 'lqv']), ('за OI/кап.', ['t', 'om'])):
            d = desc(sim(Cs.sort_values(order, ascending=[True, False])))
            R = []
            for _ in range(20):
                st = int(C.t.min() + rng.integers(0, 24 * 60))
                if lab == 'за обсягом':
                    C2 = Cs.assign(u=rng.random(len(Cs))).sort_values(['t', 'u'])
                else:
                    C2 = Cs.sort_values(order, ascending=[True, False])
                R.append(desc(sim(C2, start=st)))
            med = {k: float(np.median([x[k] for x in R])) for k in ('usd', 'p1', 'p2', 'p3', 'nm', 'm')}
            if base is None:
                base = med
            ok = med['usd'] >= 1.15 * base['usd'] and all(med[k] >= base[k] for k in ('p1', 'p2', 'p3')) and med['nm'] >= base['nm']
            print('OI/кап >= %.2f, %-18s %5d %+7.2f%% %+9.0f | %+7.0f %+7.0f %+7.0f | %3d, %+6.1f%%, %+6.0f | %7.0f | %+7.0f (%+.0f…%+.0f), на угоду %+.1f%%, нові %+.1f%% | %s'
                  % (th, lab, d['n'], d['m'], d['usd'], d['p1'], d['p2'], d['p3'], d['nn'], d['nm'], d['nusd'], d['dd'], med['usd'], min(x['usd'] for x in R), max(x['usd'] for x in R), med['m'], med['nm'],
                     'база' if (th == 0.20 and lab == 'за обсягом') else ('ТАК' if ok else 'ні')))


if __name__ == '__main__':
    main()
