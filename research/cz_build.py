"""CZ (HYPOTHESES.md 12.12.2026): 8 ознак із денних OI та ліквідацій на всіх біржах (Coinalyze) для рядків панелі WS2. Дані /tmp/cz/cz.json.gz.
ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/cz_build.py → /tmp/ws3/cz.npz"""
import os, sys, gzip, json, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np
import st_lib as S, ws2_search as W

NFN = dict(tot_om='OI на всіх біржах / капіталізація', bin_share='частка Binance в OI всіх бірж', dshare7='зміна частки Binance за 7 діб', dtot7='зміна OI всіх бірж за 7 діб', liq_l='ліквідації лонгів за добу / OI всіх бірж',
           liq_s='ліквідації шортів за добу / OI всіх бірж', liq_net7='ліквідації шортів мінус лонгів за 7 діб / OI', nex='кількість бірж із фʼючерсом')

if __name__ == '__main__':
    assert S.CG3
    Z = json.load(gzip.open('/tmp/cz/cz.json.gz', 'rt')); D0, N = Z['d0'], Z['n']; X, OL, OS, ci, t = W.load(); del OL, OS; names = S.all_names(); n = len(t); OUT = {k: np.full(n, np.nan, np.float32) for k in NFN}
    st = np.flatnonzero(np.r_[True, ci[1:] != ci[:-1]]); en = np.r_[st[1:], n]; miss = 0; arr = lambda a: np.array([np.nan if v is None else v for v in a], float)
    for a, b in zip(st, en):
        s = names[int(ci[a])]; O = Z['oi'].get(s)
        if not O:
            miss += 1; continue
        M = np.vstack([arr(v) for v in O.values()]); tot = np.nansum(M, 0); tot[tot <= 0] = np.nan; bn = arr(O['A']) if 'A' in O else np.full(N, np.nan); sh = bn / tot; nex = (M > 0).sum(0).astype(float)
        L = Z['lq'].get(s) or {}; ll = np.zeros(N); ls = np.zeros(N)
        for v in L.values():
            for j, x in enumerate(v):
                if x:
                    ll[j] += x[0]; ls[j] += x[1]
        sh7 = np.r_[np.full(7, np.nan), sh[:-7]]; t7 = np.r_[np.full(7, np.nan), tot[:-7]]; c7 = np.cumsum(ls - ll); n7 = c7 - np.r_[np.zeros(7), c7[:-7]]; n7[:6] = np.nan
        d = (t[a:b] // 24 - 1 - D0).astype(np.int64); ok = (d >= 0) & (d < N); dd = d[ok]; cap = 10 ** X['lcap'][a:b][ok].astype(float)
        for k, v in (('tot_om', tot[dd] / cap), ('bin_share', sh[dd]), ('dshare7', (sh - sh7)[dd]), ('dtot7', (tot / t7 - 1)[dd]), ('liq_l', (ll / tot)[dd]), ('liq_s', (ls / tot)[dd]), ('liq_net7', (n7 / tot)[dd]), ('nex', np.where(np.isfinite(tot[dd]), nex[dd], np.nan))):
            OUT[k][a:b][ok] = v
    np.savez('/tmp/ws3/cz.npz', **OUT); print('монет без даних %d; пропуски, %%:' % miss, {k: round(float(np.isnan(v).mean() * 100), 1) for k, v in OUT.items()}); print('медіани:', {k: round(float(np.nanmedian(v)), 4) for k, v in OUT.items()})
    om = X['om']; m = np.isfinite(om) & np.isfinite(OUT['tot_om']) & np.isfinite(OUT['bin_share']); print('перевірка: медіана OI/кап Binance (панель) %.4f; сумарний %.4f; сумарний × частка Binance %.4f; кореляція %.2f' % (np.median(om[m]), np.median(OUT['tot_om'][m]), np.median((OUT['tot_om'] * OUT['bin_share'])[m]), np.corrcoef(np.log(om[m] + 1e-6), np.log(OUT['tot_om'][m] * OUT['bin_share'][m] + 1e-6))[0, 1]))
