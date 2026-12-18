"""WAL (HYPOTHESES.md 18.12.2026 12:30): гаманці, що повторюються між монетами — 6 ознак на місячних знімках двох мереж (Ethereum через BigQuery + BNB Chain).
Усе рахується лише з минулого відносно дати знімка. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/wal_build.py → /tmp/ws3/wal.npz"""
import os, sys, json, pickle, calendar, bisect, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, ws2_search as W, hold_build as HB, hold2_build as H2

NFN = dict(ser_n='серійних гаманців серед 50 найбільших', ser_sh='частка серійних гаманців', ser_new='серійних гаманців зайшло за місяць', ser_d='зміна частки серійних гаманців за місяць',
           rep='репутація присутніх серійних гаманців', rep_new='репутація серійних гаманців, що зайшли цього місяця')
LO, HI, TOPN, MINSH = 3, 24, 50, .002


def snapshots():
    """{монета: {ym: [(адреса, частка, вид), …100 за рангом]}} з обох мереж; ym = рік*12 + місяць − 1."""
    LAB = pickle.load(open('/tmp/hold/labels_raw.pkl', 'rb')); M = {}; net = {}
    syms = json.load(open('/tmp/hold/ti_sym.json')); D = pd.read_csv('/tmp/hold/bq.csv', dtype={'a': str}); D['a'] = D.a.str.lower()
    for (ti, d), q in D.groupby(['ti', 'd']):
        s = syms[ti] if isinstance(syms, list) else syms[str(ti)]; q = q.sort_values('rk'); ym = (2000 + d // 100) * 12 + d % 100 - 1
        M.setdefault(s, {})[ym] = [(a, float(min(max(x, 0), 1.5)), HB.cat(a, LAB)) for a, x in zip(q.a.values, q.s.values)]; net[s] = 1
    B, _ = H2.bsc_raw(verbose=False)
    for s, v in B.items():
        for k, r in v.items():
            if len(k) == 4 and k.isdigit() and r.get('top'):
                d = int(k); ym = (2000 + d // 100) * 12 + d % 100 - 1
                M.setdefault(s, {})[ym] = [(a.lower(), float(x), HB.cat(a.lower(), LAB)) for a, x in r['top']]; net[s] = 2
    return M, net


if __name__ == '__main__':
    assert S.CG3
    M, net = snapshots(); names = S.all_names(); print('монет %d (Ethereum %d, BNB Chain %d), знімків %d' % (len(M), sum(1 for v in net.values() if v == 1), sum(1 for v in net.values() if v == 2), sum(len(v) for v in M.values())))
    U = {s: {ym: {a: x for a, x, c in rows[:TOPN] if c == '' and x >= MINSH} for ym, rows in v.items()} for s, v in M.items()}
    T = {s: {ym: {a for a, _, _ in rows} for ym, rows in v.items()} for s, v in M.items()}
    first = {}                                             # адреса → {монета: перший місяць серед 50 найбільших}
    for s, v in U.items():
        for ym in sorted(v):
            for a in v[ym]:
                first.setdefault(a, {}).setdefault(s, ym)
    fl = {a: sorted(d.values()) for a, d in first.items()}
    def ncoins(a, s, ym):                                  # у скількох ІНШИХ монетах адреса була серед 50 найбільших ДО цього місяця
        return bisect.bisect_left(fl[a], ym) - (1 if first[a].get(s, 10 ** 9) < ym else 0)
    # 30-денний рух ціни від 1-го числа місяця і надлишок над медіаною всіх монет
    hs = lambda ym: calendar.timegm((ym // 12, ym % 12 + 1, 1, 0, 0, 0)) // 3600
    yms = sorted({ym for v in M.values() for ym in v}); R = {}; med = {}
    for sym in names:
        try:
            d = S.load_st(sym)
        except Exception:  # noqa: BLE001
            continue
        c = pd.Series(d['c'], index=d.index if hasattr(d, 'index') else d['t']) if not isinstance(d, pd.DataFrame) else d['c']
        for ym in yms:
            h0 = hs(ym)
            try:
                a, b = c.get(h0), c.get(h0 + 720)
            except Exception:  # noqa: BLE001
                a = b = None
            if a and b and a > 0 and np.isfinite(a) and np.isfinite(b):
                R.setdefault(ym, {})[sym] = b / a - 1
    for ym, v in R.items():
        med[ym] = float(np.median(list(v.values()))) if len(v) >= 30 else np.nan
    ev = {}                                                # адреса → [(місяць, надлишок)] за заходами в монети
    for s, v in U.items():
        for ym in sorted(v):
            if ym - 1 not in T[s]:
                continue
            r = R.get(ym, {}).get(s)
            if r is None or not np.isfinite(med.get(ym, np.nan)):
                continue
            for a in v[ym]:
                if a not in T[s][ym - 1]:
                    ev.setdefault(a, []).append((ym, r - med[ym]))
    for a in ev:
        ev[a].sort()
    def rep_w(a, ym):                                      # репутація гаманця на місяць ym: заходи не пізніші за ym − 2 (їхні 30 діб уже минули)
        x = [e for m, e in ev.get(a, ()) if m <= ym - 2]
        return float(np.mean(x)) if len(x) >= 3 else None
    F = {}; stat = [0, 0, 0]
    for s, v in U.items():
        rows = []
        for ym in sorted(v):
            ser = {a: x for a, x in v[ym].items() if LO <= ncoins(a, s, ym) <= HI}; prev = ym - 1 in T[s]
            new = [a for a in ser if prev and a not in T[s][ym - 1]]
            pd_ = {a: x for a, x, _ in M[s][ym - 1]} if prev else {}
            dsh = (sum(ser.values()) - sum(pd_.get(a, 0.0) for a in ser)) if prev else np.nan
            rp = [r for r in (rep_w(a, ym) for a in ser) if r is not None]; rn = [r for r in (rep_w(a, ym) for a in new) if r is not None]
            rows.append((hs(ym), [len(ser), sum(ser.values()), len(new) if prev else np.nan, dsh, np.mean(rp) if rp else np.nan, np.mean(rn) if rn else np.nan]))
            stat[0] += 1; stat[1] += bool(ser); stat[2] += bool(rp)
        F[s] = (np.array([r[0] for r in rows]), np.array([r[1] for r in rows], float))
    print('знімків монет %d; із серійними гаманцями %d (%.0f%%); з відомою репутацією %d (%.0f%%); серійних адрес усього %d; адрес із репутацією %d' % (
        stat[0], stat[1], stat[1] / stat[0] * 100, stat[2], stat[2] / stat[0] * 100, sum(1 for a in fl if len(fl[a]) >= LO + 1), sum(1 for a in ev if len(ev[a]) >= 3)))
    X, OL, OS, ci, t = W.load(); del OL, OS, X; n = len(t); OUT = {k: np.full(n, np.nan, np.float32) for k in NFN}; nt = np.zeros(n, np.int8)
    a_ = np.searchsorted(ci, np.arange(len(names)), 'left'); b_ = np.searchsorted(ci, np.arange(len(names)), 'right')
    for c, sym in enumerate(names):
        if sym not in F or b_[c] <= a_[c]:
            continue
        h, V = F[sym]; tt = t[a_[c]:b_[c]]; j = np.searchsorted(h, tt - 24, 'right') - 1; ok = j >= 0; nt[a_[c]:b_[c]] = net[sym]
        for k, name in enumerate(NFN):
            v = np.full(len(tt), np.nan, np.float32); v[ok] = V[j[ok], k]; OUT[name][a_[c]:b_[c]] = v
    np.savez('/tmp/ws3/wal.npz', net=nt, **OUT); m = nt > 0
    print('рядків панелі з даними %d (%.0f%%) | пропуски, %%: %s | медіани: %s | 90-й процентиль: %s' % (m.sum(), m.mean() * 100, {k: round(float(np.isnan(OUT[k][m]).mean() * 100), 1) for k in NFN},
          {k: round(float(np.nanmedian(OUT[k][m])), 4) for k in NFN}, {k: round(float(np.nanquantile(OUT[k][m], .9)), 4) for k in NFN}))
