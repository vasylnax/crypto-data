"""HOLD через BigQuery (HYPOTHESES.md 12.12 і 17.12.2026): 8 ознак складу власників для рядків панелі WS2.
Дані: /tmp/hold/bq.csv (результат research/bq_holders.sql), /tmp/hold/labels_raw.pkl (мітки CoinGecko), /tmp/hold/ti_sym.json.
ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/hold_build.py → /tmp/ws3/hold.npz"""
import os, sys, json, pickle, calendar, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, ws2_search as W

NFN = dict(top10='частка 10 найбільших адрес (без спалених, пулів, мостів)', top1='частка найбільшої адреси', cex='частка на гаманцях бірж', d_cex='зміна частки на біржах за місяць',
           d_whale='зміна частки 10 найбільших адрес без мітки за місяць', newbig='нових адрес серед 20 найбільших', nh_g='зміна кількості власників за місяць', locked='частка на заблокованих адресах')
CAT = (('ex', ('hot wallet', 'cold wallet', 'custody', 'exchange', 'deposit')), ('br', ('bridge', 'gateway', 'peg')), ('pool', ('lp', 'pool', 'poolmanager')),
       ('lock', ('vesting', 'timelock', 'treasury', 'foundation', 'ecosystem', 'staking', 'vault', 'multisig', 'safe', 'non-circulating')))


def cat(a, LAB):
    if a.startswith('0x0000000000') or a.startswith('0xdead000000'):
        return 'burn'
    lab = (LAB.get(a) or '').lower()
    if lab:
        for k, ws in CAT:
            if any(w in lab for w in ws):
                return k
    return ''


def feats():
    LAB = pickle.load(open('/tmp/hold/labels_raw.pkl', 'rb')); syms = json.load(open('/tmp/hold/ti_sym.json'))
    D = pd.read_csv('/tmp/hold/bq.csv', dtype={'a': str}); D['a'] = D.a.str.lower(); D['c'] = [cat(a, LAB) for a in D.a.values]; D['s'] = D.s.fillna(0.).clip(0, 1.5)
    print('рядків', len(D), '| частка рядків за видом:', D.c.replace('', 'без мітки').value_counts(normalize=True).round(3).to_dict()); out = {}
    for ti, g in D.groupby('ti'):
        prev = None; rows = []
        for d, q in g.groupby('d'):
            q = q.sort_values('rk'); free = q[~q.c.isin(('burn', 'pool', 'br'))]; un = q[q.c == '']
            f = dict(top10=free.s.head(10).sum(), top1=free.s.head(1).sum(), cex=q.s[q.c == 'ex'].sum(), locked=q.s[q.c == 'lock'].sum(), _w=un.s.head(10).sum(), _h=float(q.h.iloc[0]) if np.isfinite(q.h.iloc[0]) else np.nan,
                     _set=set(q.a.values), _t20=list(q.a.values[:20]))
            if prev is not None and prev['_ym'] == (d // 100 * 12 + d % 100) - 1:
                f.update(d_cex=f['cex'] - prev['cex'], d_whale=f['_w'] - prev['_w'], newbig=float(sum(1 for a in f['_t20'] if a not in prev['_set'])), nh_g=f['_h'] / prev['_h'] - 1 if prev['_h'] and prev['_h'] > 0 else np.nan)
            else:
                f.update(d_cex=np.nan, d_whale=np.nan, newbig=np.nan, nh_g=np.nan)
            f['_ym'] = d // 100 * 12 + d % 100; prev = f; rows.append((calendar.timegm((2000 + d // 100, d % 100, 1, 0, 0, 0)) // 3600, [f[k] for k in NFN]))
        out[syms[ti]] = (np.array([r[0] for r in rows]), np.array([r[1] for r in rows], float))
    return out


if __name__ == '__main__':
    assert S.CG3
    F = feats(); X, OL, OS, ci, t = W.load(); del OL, OS; names = S.all_names(); n = len(t); OUT = {k: np.full(n, np.nan, np.float32) for k in NFN}; hit = 0
    a_ = np.searchsorted(ci, np.arange(len(names)), 'left'); b_ = np.searchsorted(ci, np.arange(len(names)), 'right')
    for c, sym in enumerate(names):
        if sym not in F or b_[c] <= a_[c]:
            continue
        hs, V = F[sym]; tt = t[a_[c]:b_[c]]; j = np.searchsorted(hs, tt - 24, 'right') - 1; ok = j >= 0; hit += 1
        for k, name in enumerate(NFN):
            v = np.full(len(tt), np.nan, np.float32); v[ok] = V[j[ok], k]; OUT[name][a_[c]:b_[c]] = v
    np.savez('/tmp/ws3/hold.npz', **OUT)
    print('монет із даними в панелі %d із %d (у файлі %d)' % (hit, len(names), len(F))); print('пропуски, %:', {k: round(float(np.isnan(v).mean() * 100), 1) for k, v in OUT.items()})
    print('медіани:', {k: round(float(np.nanmedian(v)), 4) for k, v in OUT.items()}); print('чверті top10:', np.nanquantile(OUT['top10'], [.25, .5, .75]).round(3), '| cex:', np.nanquantile(OUT['cex'], [.25, .5, .75]).round(3))
