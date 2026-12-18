"""WK (HYPOTHESES.md 18.12.2026 12:40): тижнева динаміка власників на BNB Chain — 6 ознак зі щотижневих знімків (понеділок 00:00 UTC).
ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/wk_build.py → /tmp/ws3/wk.npz"""
import os, sys, pickle, calendar, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np
import st_lib as S, ws2_search as W, hold2_build as H2

NFN = dict(d_cex7='зміна частки бірж за 7 днів', d_whale7='зміна частки 10 найбільших без мітки за 7 днів', newbig7='нових адрес серед 20 найбільших за 7 днів', nh_g7='зміна кількості власників за 7 днів',
           d_cex28='зміна частки бірж за 4 тижні', d_whale28='зміна частки 10 найбільших без мітки за 4 тижні')

if __name__ == '__main__':
    assert S.CG3
    LAB = pickle.load(open('/tmp/hold/labels_raw.pkl', 'rb')); D, complete = H2.bsc_raw(); assert complete; F = {}
    for s, v in D.items():
        ks = sorted(k for k in v if k.startswith('w')); f = {}
        for k in ks:
            y, m, d = (int(x) for x in k[1:].split('-')); h = calendar.timegm((y, m, d, 0, 0, 0)) // 3600; r = H2.rec_feat(v[k], LAB)
            if r is not None:
                f[h] = r
        rows = []
        for h in sorted(f):
            a = f[h]; p7 = f.get(h - 168); p28 = f.get(h - 672)
            d7 = H2.delta(a, p7) if p7 else dict(d_cex=np.nan, d_whale=np.nan, newbig=np.nan, nh_g=np.nan); d28 = H2.delta(a, p28) if p28 else dict(d_cex=np.nan, d_whale=np.nan)
            rows.append((h, [d7['d_cex'], d7['d_whale'], d7['newbig'], d7['nh_g'], d28['d_cex'], d28['d_whale']]))
        if rows:
            F[s] = (np.array([r[0] for r in rows]), np.array([r[1] for r in rows], float))
    X, OL, OS, ci, t = W.load(); del OL, OS, X; names = S.all_names(); n = len(t); OUT = {k: np.full(n, np.nan, np.float32) for k in NFN}; hit = 0
    a_ = np.searchsorted(ci, np.arange(len(names)), 'left'); b_ = np.searchsorted(ci, np.arange(len(names)), 'right')
    for c, sym in enumerate(names):
        if sym not in F or b_[c] <= a_[c]:
            continue
        h, V = F[sym]; tt = t[a_[c]:b_[c]]; j = np.searchsorted(h, tt - 24, 'right') - 1; ok = (j >= 0) & (tt - h[np.maximum(j, 0)] <= 24 + 8 * 24); hit += 1     # знімок не старший за 8 діб + 24 год
        for k, name in enumerate(NFN):
            v = np.full(len(tt), np.nan, np.float32); v[ok] = V[j[ok], k]; OUT[name][a_[c]:b_[c]] = v
    np.savez('/tmp/ws3/wk.npz', **OUT); m = np.isfinite(OUT['d_cex7'])
    print('монет BNB Chain у панелі %d; рядків з даними %d (%.1f%% панелі) | пропуски серед них, %%: %s | третини: %s' % (hit, m.sum(), m.mean() * 100, {k: round(float(np.isnan(OUT[k][m]).mean() * 100), 1) for k in NFN},
          {k: [round(float(x), 5) for x in np.nanquantile(OUT[k][m], [1 / 3, 2 / 3])] for k in NFN}))
