"""HOLD-BSC (HYPOTHESES.md 17.12.2026 19:25): ті самі 8 ознак складу власників на двох мережах — Ethereum (BigQuery) + BNB Chain (nr_logs.py).
Дані BNB Chain: /tmp/hold/nrl/nrl_<k>.json.gz (гілки bt-nrl-0…5). Мітки — той самий словник /tmp/hold/labels_raw.pkl.
ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/hold2_build.py → /tmp/ws3/hold2.npz (рядки панелі) і /tmp/hold/bsc_feat.pkl (усі знімки BNB Chain)"""
import os, sys, json, gzip, glob, pickle, calendar, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np
import st_lib as S, ws2_search as W, hold_build as HB

NFN = HB.NFN


def bsc_raw(verbose=True):
    """{монета: {ключ: знімок}} з усіх частин; монети, де залишок найбільшої адреси розходиться з вузлом > 2% більш ніж на чверті звірок, вилучено."""
    D = {}; meta = []
    for fn in sorted(glob.glob('/tmp/hold/nrl/nrl_*.json.gz')):
        d = json.load(gzip.open(fn, 'rt')); m = d.pop('_meta'); meta.append((m['shard'], m['done'])); D.update(d)
    bad = []
    for s, v in D.items():
        b1 = [r['b1'] for r in v.values() if 'b1' in r]
        if b1 and sum(abs(x - 1) > .02 for x in b1) / len(b1) > .25:
            bad.append(s)
    if verbose:
        print('BNB Chain: частин %d (готових %d), монет %d, знімків %d; вилучено за звіркою: %s' % (len(meta), sum(1 for _, d in meta if d), len(D), sum(len(v) for v in D.values()), bad))
    for s in bad:
        del D[s]
    return D, all(d for _, d in meta) and len(meta) == 6


def rec_feat(rec, LAB):
    """Ознаки одного знімка в тих самих означеннях, що й hold_build.feats (частки — від суми залишків)."""
    top = rec.get('top') or []
    if not top:
        return None
    a = [x[0].lower() for x in top]; s = np.clip(np.array([x[1] for x in top], float), 0, 1.5); c = [HB.cat(x, LAB) for x in a]
    free = [s[i] for i in range(len(a)) if c[i] not in ('burn', 'pool', 'br')]; un = [s[i] for i in range(len(a)) if c[i] == '']
    return dict(top10=float(sum(free[:10])), top1=float(sum(free[:1])), cex=float(sum(s[i] for i in range(len(a)) if c[i] == 'ex')), locked=float(sum(s[i] for i in range(len(a)) if c[i] == 'lock')),
                _w=float(sum(un[:10])), _h=float(rec.get('n') or np.nan), _set=set(a), _t20=a[:20])


def delta(f, p):
    """Зміни між двома знімками (поточний f, попередній p) — як у hold_build."""
    return dict(d_cex=f['cex'] - p['cex'], d_whale=f['_w'] - p['_w'], newbig=float(sum(1 for a in f['_t20'] if a not in p['_set'])), nh_g=f['_h'] / p['_h'] - 1 if p['_h'] and p['_h'] > 0 else np.nan)


def bsc_monthly(D, LAB):
    out = {}
    for s, v in D.items():
        prev = None; rows = []
        for k in sorted(k for k in v if len(k) == 4 and k.isdigit()):
            f = rec_feat(v[k], LAB)
            if f is None:
                prev = None; continue
            d = int(k); ym = d // 100 * 12 + d % 100
            f.update(delta(f, prev) if prev is not None and prev['_ym'] == ym - 1 else dict(d_cex=np.nan, d_whale=np.nan, newbig=np.nan, nh_g=np.nan))
            f['_ym'] = ym; prev = f; rows.append((calendar.timegm((2000 + d // 100, d % 100, 1, 0, 0, 0)) // 3600, [f[x] for x in NFN]))
        if rows:
            out[s] = (np.array([r[0] for r in rows]), np.array([r[1] for r in rows], float))
    return out


if __name__ == '__main__':
    assert S.CG3
    LAB = pickle.load(open('/tmp/hold/labels_raw.pkl', 'rb')); D, complete = bsc_raw(); FB = bsc_monthly(D, LAB); FE = HB.feats(); assert not set(FB) & set(FE)
    cats = {}
    for s, v in D.items():
        for k, r in v.items():
            if len(k) == 4:
                for a, sh in (r.get('top') or [])[:100]:
                    c = HB.cat(a.lower(), LAB) or 'без мітки'; cats[c] = cats.get(c, 0) + 1
    tot = sum(cats.values()); print('BNB Chain, частка рядків за видом (місячні знімки):', {k: round(v / tot, 3) for k, v in sorted(cats.items(), key=lambda x: -x[1])})
    F = dict(FE); F.update(FB); X, OL, OS, ci, t = W.load(); del OL, OS; names = S.all_names(); n = len(t); OUT = {k: np.full(n, np.nan, np.float32) for k in NFN}; net = np.zeros(n, np.int8); hit = [0, 0]
    a_ = np.searchsorted(ci, np.arange(len(names)), 'left'); b_ = np.searchsorted(ci, np.arange(len(names)), 'right')
    for c, sym in enumerate(names):
        if sym not in F or b_[c] <= a_[c]:
            continue
        hs, V = F[sym]; tt = t[a_[c]:b_[c]]; j = np.searchsorted(hs, tt - 24, 'right') - 1; ok = j >= 0; hit[sym in FB] += 1; net[a_[c]:b_[c]] = 2 if sym in FB else 1
        for k, name in enumerate(NFN):
            v = np.full(len(tt), np.nan, np.float32); v[ok] = V[j[ok], k]; OUT[name][a_[c]:b_[c]] = v
    np.savez('/tmp/ws3/hold2.npz', net=net, **OUT); pickle.dump(dict(D=D, complete=complete), open('/tmp/hold/bsc_raw.pkl', 'wb'))
    print('монет із даними в панелі: Ethereum %d, BNB Chain %d (у файлах %d і %d); усі частини BNB Chain готові: %s' % (hit[0], hit[1], len(FE), len(FB), complete))
    for lab, m in (('Ethereum', net == 1), ('BNB Chain', net == 2), ('разом', net > 0)):
        print('%-10s рядків %7d (%.0f%% панелі) | пропуски, %%: %s | медіани: %s' % (lab, m.sum(), m.mean() * 100, {k: round(float(np.isnan(OUT[k][m]).mean() * 100), 1) for k in NFN}, {k: round(float(np.nanmedian(OUT[k][m])), 4) for k in NFN}))
