"""CZ, L1 з місцями (HYPOTHESES.md 12.12.2026): чи «без нижньої третини за часткою Binance в OI всіх бірж» дає більше $ у роботі ROB в обох періодах.
ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/cz_l1.py"""
import os, sys, gzip, json, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np
import st_lib as S, rob_run as RB

if __name__ == '__main__':
    Z = json.load(gzip.open('/tmp/cz/cz.json.gz', 'rt')); D0, N = Z['d0'], Z['n']; C = RB.cands(); SH = {}
    for s, O in Z['oi'].items():
        M = np.array([[np.nan if v is None else v for v in a] for a in O.values()], float); tot = np.nansum(M, 0); tot[tot <= 0] = np.nan
        SH[s] = (np.array([np.nan if v is None else v for v in O['A']], float) if 'A' in O else np.full(N, np.nan)) / tot
    d = (C.t.values // 24 - 1 - D0).astype(int); sh = np.array([SH[s][j] if s in SH and 0 <= j < N else np.nan for s, j in zip(C.s.values, d)]); l1 = (C.k == 'L1').values
    print('кандидатів L1 %d, із часткою %d; частка Binance: медіана %.2f, третини %.3f / %.3f' % (l1.sum(), np.isfinite(sh[l1]).sum(), np.nanmedian(sh[l1]), *np.nanquantile(sh[l1], [1 / 3, 2 / 3])))
    for lab, keep in (('L1 як є', np.ones(len(C), bool)), ('без частки < 0.731 (невідомі лишаю)', ~l1 | ~(sh < .731)), ('лише частка >= 0.731', ~l1 | (sh >= .731)), ('лише частка >= 0.876', ~l1 | (sh >= .876))):
        res = []
        for sd in range(5):
            T, _ = RB.run(C[keep].reset_index(drop=True), ['L1'], (), sd); u = RB.CFG['L1']['usd']; y = np.where(T.t.values < S.T_Y2, 0, np.where(T.t.values < S.T_L, 1, 2)); o = np.argsort(T.tx.values); eq = np.cumsum(T.r.values[o] * u)
            res.append([(y == k).sum() for k in range(3)] + [T.r.values[y == k].sum() * u for k in range(3)] + [(np.maximum.accumulate(eq) - eq).max(), T.r.mean() * 100, (T.r <= -.29).mean() * 100])
        m = np.median(np.array(res, float), 0); print('%-38s угод %3.0f / %3.0f / %3.0f | $ %+7.0f / %+7.0f / %+7.0f | просадка $%5.0f | на угоду %+5.1f%% | стопів %2.0f%%' % (lab, *m))
