"""LF2 (HYPOTHESES.md 11.12.2026): LF із 6 слотами — фільтр розмивання, частка в обігу як фільтр або як черга. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/lf2_run.py"""
import os, sys, gzip, json, heapq, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S

USD, SLOTS = 150.0, 6


def feats(C):
    SUP = S.supply_hist(); SN = json.load(gzip.open('/tmp/cgsnap/last.json.gz', 'rt'))['sup']; H = json.load(gzip.open('/tmp/cgx/cg3_hist.json.gz', 'rt')); d = (C.t.values // 24).astype(int); dil = np.full(len(C), np.nan); fl = np.full(len(C), np.nan)
    for s, ix in C.groupby('s').indices.items():
        sup = SUP.get(s)
        if sup is None or not len(sup):
            continue
        sv = sup.reindex(range(int(sup.index.min()), int(sup.index.max()) + 1)).ffill(limit=5); a = sv.reindex(d[ix] - 1).values; b = sv.reindex(d[ix] - 91).values
        dil[ix] = np.where((a > 0) & (b > 0), a / b - 1, np.nan); v = SN.get(s); mx = (v[4] or v[3]) if v else None
        if mx and s in H:
            fl[ix] = a * H[s]['mult'] / mx
    return dil, fl


def run(C, keep, prio=None, seed=0):
    rng = np.random.default_rng(seed); C = C[keep].copy(); C['u'] = rng.random(len(C)); C['p'] = prio[keep] if prio is not None else 0.0; C = C.sort_values(['t', 'p', 'u'])
    opn = set(); last = {}; heap = []; out = []
    for s, t, tx, r in zip(C.s.values, C.t.values, C.tx.values, C.r.values):
        while heap and heap[0][0] <= t:
            opn.discard(heapq.heappop(heap)[1])
        if s in opn or t < last.get(s, -10 ** 9) + 168 or len(opn) >= SLOTS:
            continue
        opn.add(s); last[s] = t; heapq.heappush(heap, (tx, s)); out.append((t, tx, r))
    return pd.DataFrame(out, columns=['t', 'tx', 'r'])


if __name__ == '__main__':
    assert S.CG3
    C = pd.read_pickle('/tmp/ws3/rob_c.pkl'); C = C[C.k == 'LF'].reset_index(drop=True); dil, fl = feats(C); print('сигналів-годин LF: %d; з розмиванням %d, з часткою в обігу %d' % (len(C), np.isfinite(dil).sum(), np.isfinite(fl).sum()))
    nodil = ~(dil >= 0.109); D = lambda y, m: int(pd.Timestamp(y, m, 1).timestamp() // 3600); P = [(D(2023, 11), D(2024, 11)), (D(2024, 11), D(2025, 11)), (D(2025, 11), D(2027, 1))]
    V = [('A як є', np.ones(len(C), bool), None), ('B без сильного розмивання', nodil, None), ('C = B + частка в обігу < 0.59', nodil & ~(fl >= 0.59), None), ('D = B + лише частка в обігу <= 0.21', nodil & (fl <= 0.21), None),
         ('E = B + черга за меншою часткою в обігу', nodil, np.where(np.isfinite(fl), fl, 9.0))]
    print('%-42s %5s %9s %9s | %-34s | %-28s | %8s' % ('варіант', 'угод', 'на угоду', 'разом $', 'на угоду по роках', '$ по роках', 'просадка')); R = {}
    for nm, keep, prio in V:
        res = []
        for sd in range(5):
            T = run(C, keep, prio, sd); eq = (T.sort_values('tx').r * USD).cumsum().values
            res.append([len(T), T.r.mean() * 100, T.r.sum() * USD] + [T[(T.t >= a) & (T.t < b)].r.mean() * 100 for a, b in P] + [T[(T.t >= a) & (T.t < b)].r.sum() * USD for a, b in P] + [(np.maximum.accumulate(eq) - eq).max(), (T.r > 0).mean() * 100])
        m = np.median(np.array(res), 0); R[nm] = m
        print('%-42s %5.0f %+8.2f%% %+9.0f | %+9.2f%% %+9.2f%% %+9.2f%%    | %+8.0f %+8.0f %+8.0f | %8.0f  (плюсових %.0f%%)' % ((nm,) + tuple(m)))
    b = R['B без сильного розмивання']
    for nm in list(R)[2:]:
        m = R[nm]; ok = m[1] > b[1] and m[2] > b[2] and all(m[3 + i] > b[3 + i] for i in range(3)) and all(m[6 + i] > b[6 + i] for i in range(3)); print('%s: %s' % (nm, 'кращий за B у кожному році' if ok else 'не кращий за B у кожному році'))
