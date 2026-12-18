"""NAM (HYPOTHESES.md 18.12.2026 13:20): названі гаманці — Binance окремо, інші біржі, фонди й маркетмейкери поіменно; 6 ознак на місячних знімках двох мереж.
Мітки: /tmp/hold/named_labels.pkl (відкриті набори Etherscan / BscScan, перші 12 знаків адреси → (вид, назва, підпис)).
ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/nam_build.py → /tmp/ws3/nam.npz"""
import os, sys, pickle, calendar, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np
import st_lib as S, ws2_search as W, wal_build as WL

NFN = dict(bin_sh='частка на гаманцях Binance', d_bin='зміна частки Binance за місяць', d_oth='зміна частки інших названих бірж за місяць', fund_sh='частка названих фондів і маркетмейкерів',
           fund_d='зміна частки названих фондів за місяць', fund_new='названих фондів зайшло за місяць')

if __name__ == '__main__':
    assert S.CG3
    N = pickle.load(open('/tmp/hold/named_labels.pkl', 'rb')); M, net = WL.snapshots(); names = S.all_names(); F = {}
    kind = lambda a: ('bin' if N[a][1] == 'binance' else 'oth') if a in N and N[a][0] == 'ex' else ('fund' if a in N and N[a][0] == 'fund' else '')
    hs = lambda ym: calendar.timegm((ym // 12, ym % 12 + 1, 1, 0, 0, 0)) // 3600
    for s, v in M.items():
        rows = []; prev = None
        for ym in sorted(v):
            sh = dict(bin=0.0, oth=0.0, fund=0.0); fset = set(); allset = set()
            for a, x, _ in v[ym]:
                k = kind(a); allset.add(a)
                if k:
                    sh[k] += x
                if k == 'fund':
                    fset.add(a)
            ok = prev is not None and prev[0] == ym - 1
            rows.append((hs(ym), [sh['bin'], sh['bin'] - prev[1]['bin'] if ok else np.nan, sh['oth'] - prev[1]['oth'] if ok else np.nan, sh['fund'], sh['fund'] - prev[1]['fund'] if ok else np.nan,
                                  float(len([a for a in fset if a not in prev[2]])) if ok else np.nan]))
            prev = (ym, sh, allset)
        F[s] = (np.array([r[0] for r in rows]), np.array([r[1] for r in rows], float))
    X, OL, OS, ci, t = W.load(); del OL, OS, X; n = len(t); OUT = {k: np.full(n, np.nan, np.float32) for k in NFN}; nt = np.zeros(n, np.int8)
    a_ = np.searchsorted(ci, np.arange(len(names)), 'left'); b_ = np.searchsorted(ci, np.arange(len(names)), 'right')
    for c, sym in enumerate(names):
        if sym not in F or b_[c] <= a_[c]:
            continue
        h, V = F[sym]; tt = t[a_[c]:b_[c]]; j = np.searchsorted(h, tt - 24, 'right') - 1; ok = j >= 0; nt[a_[c]:b_[c]] = net[sym]
        for k, name in enumerate(NFN):
            v = np.full(len(tt), np.nan, np.float32); v[ok] = V[j[ok], k]; OUT[name][a_[c]:b_[c]] = v
    np.savez('/tmp/ws3/nam.npz', net=nt, **OUT); m = nt > 0
    print('рядків панелі з даними %d (%.0f%%) | третини: %s | частка рядків із ненульовим: %s' % (m.sum(), m.mean() * 100, {k: [round(float(x), 5) for x in np.nanquantile(OUT[k][m], [1 / 3, 2 / 3])] for k in NFN},
          {k: round(float((np.nan_to_num(OUT[k][m]) != 0).mean()), 3) for k in NFN}))
