"""SP2 (HYPOTHESES.md 11.12.2026): поріг OI/кап. для L1 з 8 слотами на капіталізації CG3. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/sp2_run.py"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
import st_lib as S, l1a_run as A

Y = [('Р1', A.D(2023, 11, 1), A.D(2024, 11, 1)), ('Р2', A.D(2024, 11, 1), A.D(2025, 11, 1)), ('Р3', A.D(2025, 11, 1), A.D(2027, 1, 1))]


def sim(Cs, slots=8):
    opn = {}; last = {}; tr = []
    for t, ci, r, tx in zip(Cs.t.values, Cs.ci.values, Cs.r.values, Cs.tx.values):
        for k in [k for k, v in opn.items() if v <= t]:
            del opn[k]
        if ci in opn or t < last.get(ci, -10 ** 9) + 168 or len(opn) >= slots:
            continue
        opn[ci] = tx; last[ci] = t; tr.append((t, r, tx))
    return pd.DataFrame(tr, columns=['t', 'r', 'tx'])


def desc(T):
    E = T.sort_values('tx'); eq = (E.r * 500).cumsum().values
    d = dict(n=len(T), m=T.r.mean() * 100, usd=T.r.sum() * 500, dd=(np.maximum.accumulate(eq) - eq).max() if len(eq) else 0.0)
    for nm, a, b in Y:
        q = (T.t >= a) & (T.t < b); d[nm] = T.r[q].sum() * 500; d['n' + nm] = int(q.sum())
    return d


def main():
    assert S.CG3
    H = A.load(); names = S.all_names(); m = A.mask(H, om=0.2); rows = []
    for ci, g in H[m].groupby('ci'):
        df = S.load_st(names[ci]); df = df.loc[:df.c.last_valid_index()]; t0 = int(df.index[0]); tail = bool(g['tail'].iloc[0] > 0)
        h, l, c = (df[k].values.astype(np.float64) for k in ('h', 'l', 'c')); P = np.cumsum(df.fr.values.astype(np.float64))
        for t, om in zip(g.t.values, g.om.values):
            r, jx = A.tool(h, l, c, P, int(t) - t0, 0.30, 1.0, 0, 0, 0, 0, 0, 720, S.COST, S.SLIP, tail)
            if jx >= 0:
                rows.append((int(t), ci, r, jx + t0, om))
    C = pd.DataFrame(rows, columns=['t', 'ci', 'r', 'tx', 'om']); rng = np.random.default_rng(21); base = None
    print('%-16s %5s %9s %9s | %-16s %-16s %-16s | %8s | %s' % ('поріг OI/кап.', 'угод', 'на угоду', 'разом $', 'Р1: угод, $', 'Р2: угод, $', 'Р3: угод, $', 'просадка', 'пропоную?'))
    for th in (0.20, 0.25, 0.30, 0.40, 0.50):
        Cs = C[C.om >= th]; R = [desc(sim(Cs.assign(u=rng.random(len(Cs))).sort_values(['t', 'u']))) for _ in range(20)]
        md = {k: float(np.median([x[k] for x in R])) for k in R[0]}
        if base is None:
            base = md
        ok = md['usd'] >= 1.15 * base['usd'] and all(md[k] >= base[k] for k in ('Р1', 'Р2', 'Р3')) and md['dd'] <= base['dd']
        print('>= %.2f          %5.0f %+8.2f%% %+9.0f | %3.0f, %+8.0f   %3.0f, %+8.0f   %3.0f, %+8.0f   | %8.0f | %s   (разом $ мін…макс: %+.0f…%+.0f)'
              % (th, md['n'], md['m'], md['usd'], md['nР1'], md['Р1'], md['nР2'], md['Р2'], md['nР3'], md['Р3'], md['dd'], 'база' if th == 0.20 else ('ТАК' if ok else 'ні'), min(x['usd'] for x in R), max(x['usd'] for x in R)))


if __name__ == '__main__':
    main()
