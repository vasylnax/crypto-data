"""EX-1 (HYPOTHESES.md 11.12.2026): виходи L1 на порозі 0.40, капіталізація CG3, 8 слотів по $750. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/ex1_run.py"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
import st_lib as S, l1a_run as A

USD = 750.0; Y = [('Р1', A.D(2023, 11, 1), A.D(2024, 11, 1)), ('Р2', A.D(2024, 11, 1), A.D(2025, 11, 1)), ('Р3', A.D(2025, 11, 1), A.D(2027, 1, 1))]
V = {}
for st in (0.2, 0.3, 0.4, 0.5):
    for tp in (0.5, 1.0, 2.0, 1e9):
        for hd in (336, 720, 1440):
            V[('G', st, tp, hd)] = (st, tp, 0, 0, 0, 0, 0, hd)
for tr in (0.3, 0.4):
    for hd in (720, 1440):
        V[('трейлінг %d%%' % (tr * 100), 0.3, 1e9, hd)] = (0.3, 1e9, tr, 0, 0, 0, 0, hd)
for be in (0.3, 0.5):
    V[('беззбиток після +%d%%' % (be * 100), 0.3, 1.0, 720)] = (0.3, 1.0, 0, be, 0, 0, 0, 720)
V[('вихід на 7-й день, якщо в мінусі', 0.3, 1.0, 720)] = (0.3, 1.0, 0, 0, 0, 0, 168, 720)
BASE = ('G', 0.3, 1.0, 720)


def name(k):
    return ('стоп %d / %s / %d діб' % (k[1] * 100, 'тейк %d%%' % (k[2] * 100) if k[2] < 1e6 else 'без тейка', k[3] // 24)) if k[0] == 'G' else '%s (%d діб)' % (k[0], k[3] // 24)


def main():
    assert S.CG3
    H = A.load(); names = S.all_names(); G = H[A.mask(H, om=0.4)]; keys = list(V); rows = []; RR = {k: [] for k in keys}; TX = {k: [] for k in keys}
    for ci, g in G.groupby('ci'):
        df = S.load_st(names[ci]); df = df.loc[:df.c.last_valid_index()]; t0 = int(df.index[0]); tail = bool(g['tail'].iloc[0] > 0)
        h, l, c = (df[q].values.astype(np.float64) for q in ('h', 'l', 'c')); P = np.cumsum(df.fr.values.astype(np.float64))
        for t in g.t.values:
            rows.append((int(t), ci))
            for k in keys:
                p = V[k]; r, jx = A.tool(h, l, c, P, int(t) - t0, p[0], p[1], p[2], p[3], p[4], p[5], p[6], p[7], S.COST, S.SLIP, tail); RR[k].append(r); TX[k].append(jx + t0 if jx >= 0 else -1)
    C = pd.DataFrame(rows, columns=['t', 'ci']); rng = np.random.default_rng(9); orders = [np.lexsort((rng.random(len(C)), C.t.values)) for _ in range(10)]
    print('годин сигналу L1 (OI/кап >= 0.40): %d, монет %d' % (len(C), C.ci.nunique()), flush=True)
    tt, cc = C.t.values, C.ci.values; res = {}
    for k in keys:
        r = np.array(RR[k]); tx = np.array(TX[k]); out = []
        for o in orders:
            opn = {}; last = {}; tr = []
            for i in o:
                if tx[i] < 0 or not np.isfinite(r[i]):
                    continue
                t = tt[i]; ci = cc[i]
                for q in [q for q, v in opn.items() if v <= t]:
                    del opn[q]
                if ci in opn or t < last.get(ci, -10 ** 9) + 168 or len(opn) >= 8:
                    continue
                opn[ci] = tx[i]; last[ci] = t; tr.append((t, r[i], tx[i]))
            T = np.array(tr); eq = np.cumsum(T[np.argsort(T[:, 2]), 1] * USD); d = dict(n=len(T), m=T[:, 1].mean() * 100, usd=T[:, 1].sum() * USD, dd=(np.maximum.accumulate(eq) - eq).max(), days=(T[:, 2] - T[:, 0]).mean() / 24)
            for nm, a, b in Y:
                d[nm] = T[(T[:, 0] >= a) & (T[:, 0] < b), 1].sum() * USD
            out.append(d)
        res[k] = {q: float(np.median([x[q] for x in out])) for q in out[0]}
    b = res[BASE]; ok = {k: (v['usd'] >= 1.15 * b['usd'] and all(v[y] >= b[y] for y in ('Р1', 'Р2', 'Р3')) and v['dd'] <= b['dd']) for k, v in res.items()}
    ST, TP, HD = (0.2, 0.3, 0.4, 0.5), (0.5, 1.0, 2.0, 1e9), (336, 720, 1440)

    def neigh(k):
        if k[0] != 'G':
            return False
        i, j, q = ST.index(k[1]), TP.index(k[2]), HD.index(k[3]); out = []
        for di, dj, dq in ((-1, 0, 0), (1, 0, 0), (0, -1, 0), (0, 1, 0), (0, 0, -1), (0, 0, 1)):
            a, c_, e = i + di, j + dj, q + dq
            if 0 <= a < 4 and 0 <= c_ < 4 and 0 <= e < 3:
                out.append(ok[('G', ST[a], TP[c_], HD[e])])
        return any(out)
    print('%-36s %5s %8s %9s | %8s %8s %8s | %8s | %5s | %s' % ('вихід', 'угод', 'на угоду', 'разом $', 'Р1 $', 'Р2 $', 'Р3 $', 'просадка', 'діб', 'умови'))
    for k in sorted(keys, key=lambda k: -res[k]['usd']):
        v = res[k]; print('%-36s %5.0f %+7.1f%% %+9.0f | %+8.0f %+8.0f %+8.0f | %8.0f | %5.1f | %s' % (name(k), v['n'], v['m'], v['usd'], v['Р1'], v['Р2'], v['Р3'], v['dd'], v['days'],
              'БАЗА' if k == BASE else ('ТАК + сусід' if ok[k] and neigh(k) else 'так, але без сусіда' if ok[k] else '')))
    pd.to_pickle(res, '/tmp/ws3/ex1.pkl')


if __name__ == '__main__':
    main()
