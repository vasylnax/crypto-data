"""SQZ4 (HYPOTHESES.md 10.12.2026): фільтри «памп видихається» для шорту сквізу; підбір на старшій половині, перевірка на новішій."""
import os, sys, pickle, itertools; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import numpy as np, pandas as pd
from sqz_run import dense, smap, fuel, hourly, FEE
from sqz3_run import sec_exit, hr_exit, funding
from pm_run import supply_map

SAMPLES = [(1, os.path.join(HERE, 'replay', 'sqz_events.csv'), '/tmp/sqz'), (2, os.path.join(HERE, 'replay', 'sqz2_events.csv'), '/tmp/sqz2')]
MDIR = '/tmp/sqzm'
ENTRIES = ['A16', 'E15', 'E30', 'E60']
FEATS = {'dur': 'тривалість сквізу, хв', 'above14': 'хв вище x1.4', 'oi_sq': 'зміна OI під час сквізу', 'oi7': 'зміна OI за 7 днів до', 'fund': 'фандинг перед сквізом',
         'cap': 'капіталізація', 'oiv': 'вартість OI', 'qv24': 'обіг за добу до', 'peak_age': 'днів від піку', 'pump': 'розмір попереднього пампу',
         'vdecay': 'згасання обсягу', 'buy5': 'частка купівель 5 хв', 'fuel_up': 'паливо вгорі', 'dtop': 'зміна перекосу топ-трейдерів'}
STOP = 1.5


def trade(H, Lo, C, s, n, A, ho, hh, hl, hc, h0, fr, tpl, pess, hold=168):
    Ep = C[s + 1] if not pess else np.min(Lo[s + 1:s + 4])
    tp = tpl(Ep); st = Ep * (1 + STOP); te = A + s + 1
    b = min(n, s + 1 + hold * 3600)
    X, kind, k = sec_exit(H, Lo, C, s + 2, b, st, tp, pess); tx = A + k
    if kind == 2 and s + 1 + hold * 3600 > n:
        a = (A + n) // 3600 - h0; bh = min((te + hold * 3600 - 1) // 3600 - h0, len(hh) - 1)
        if bh >= a:
            X, kind, kh = hr_exit(ho, hh, hl, hc, a, bh, st, tp); tx = (kh + h0) * 3600 + (1800 if kind != 0 else 3600)
        else:
            kind = 0
    elif kind == 2:
        kind = 0
    return max((Ep - X) / Ep - FEE + funding(fr, te, tx), -STOP - FEE), kind


def main():
    rows = []; last = {}
    allE = []
    for smp, evf, td in SAMPLES:
        E = pd.read_csv(evf); E['smp'] = smp; E['td'] = td; allE.append(E)
    allE = pd.concat(allE).reset_index(drop=True)
    for s_ in allE.sym.unique():
        df = hourly(s_); cc = df.c.dropna(); last[s_] = float(cc.iloc[-1]) if len(cc) else None
    SUP = supply_map(last)
    for ev in allE.itertuples():
        fn = os.path.join(ev.td, '%s_%d.npz' % (ev.sym, ev.t))
        if not os.path.exists(fn):
            continue
        z = np.load(fn); i = int(ev.t); A, B = (i - 1) * 3600, (i + 31) * 3600; n = B - A
        O, H, Lo, C = dense(z['sec'], z['p'], A, B); p0 = float(ev.p0)
        vol = np.zeros(n); bqv = np.zeros(n); jj = z['sec'] - A; g = (jj >= 0) & (jj < n)
        vol[jj[g]] = z['v'][g, 0] + z['v'][g, 1]; bqv[jj[g]] = z['v'][g, 0]
        up = np.flatnonzero(H[3600:3 * 3600] >= 1.25 * p0)
        if not len(up):
            continue
        s0 = 3600 + up[0]
        df = hourly(ev.sym); h0 = int(df.index[0]); ho, hh, hl, hc = (df[k].values.astype(np.float64) for k in ('o', 'h', 'l', 'c')); fr = df.fr
        M = smap(ev.sym, i, p0)
        # попередній памп: пік за 60 днів і мінімум за 90 днів до піку
        w = df.loc[i - 1440:i - 1]; pk_t = int(w.h.idxmax()); pk = float(w.h.max()); pre = df.loc[pk_t - 2160:pk_t].l.min()
        oiv = float(df.oi.get(i - 1, np.nan)) * p0
        mt = None; mf = os.path.join(MDIR, '%s_%d.csv' % (ev.sym, i))
        if os.path.exists(mf):
            mt = pd.read_csv(mf)
        # входи
        sig = {}
        q = np.flatnonzero(H[s0:8 * 3600] >= 1.6 * p0)
        if len(q):
            sig['A16'] = s0 + q[0]
        lim = min(n - 5, s0 + 12 * 3600); rm = -1.0; last_hi = s0; armed = False; pend = {15: None, 30: None, 60: None}
        for k in range(s0, lim):
            if H[k] > rm:
                rm = H[k]; last_hi = k
            if rm >= 1.6 * p0:
                armed = True
            if armed and C[k] >= 1.3 * p0:
                for mm in (15, 30, 60):
                    if pend[mm] is None and k - last_hi >= mm * 60:
                        pend[mm] = k
            if all(v is not None for v in pend.values()):
                break
        for mm in (15, 30, 60):
            if pend[mm] is not None:
                sig['E%d' % mm] = pend[mm]
        for nm, s in sig.items():
            if s + 4 >= n:
                continue
            te = A + s + 1
            v5 = np.convolve(vol[s0:s + 1], np.ones(300), 'valid') if s + 1 - s0 >= 300 else np.array([vol[s0:s + 1].sum()])
            f = dict(dur=(s - s0) / 60, above14=(C[s0:s + 1] >= 1.4 * p0).sum() / 60, oi7=ev.oi7, fund=ev.fund, qv24=ev.qv24, oiv=oiv,
                     cap=SUP[ev.sym] * p0 if ev.sym in SUP else np.nan, peak_age=(i - pk_t) / 24, pump=pk / pre if pre > 0 else np.nan,
                     vdecay=vol[max(s0, s - 299):s + 1].sum() / (v5.max() + 1e-9), buy5=bqv[max(s0, s - 299):s + 1].sum() / (vol[max(s0, s - 299):s + 1].sum() + 1e-9),
                     fuel_up=fuel(M, np.max(H[s0:s + 1]), 2 * np.max(H[s0:s + 1])), oi_sq=np.nan, dtop=np.nan)
            if mt is not None and len(mt):
                pre_m = mt[mt.ts <= i * 3600]; now_m = mt[mt.ts <= te]
                if len(pre_m) and len(now_m) and pre_m.sum_open_interest.iloc[-1] > 0:
                    f['oi_sq'] = now_m.sum_open_interest.iloc[-1] / pre_m.sum_open_interest.iloc[-1] - 1
                    f['dtop'] = now_m.sum_toptrader_long_short_ratio.iloc[-1] - pre_m.sum_toptrader_long_short_ratio.iloc[-1]
            r = dict(entry=nm, sym=ev.sym, t=i, smp=ev.smp, lvl=C[s] / p0, **f)
            for pess in (0, 1):
                r['pn%d' % pess], r['kind%d' % pess] = trade(H, Lo, C, s, n, A, ho, hh, hl, hc, h0, fr, lambda e: 1.3 * p0, pess)
            r['pn50'], r['kind50'] = trade(H, Lo, C, s, n, A, ho, hh, hl, hc, h0, fr, lambda e: 0.5 * e, 0)
            rows.append(r)
    R = pd.DataFrame(rows); mid = np.median(allE.t.values); R['tr'] = R.t < mid
    pickle.dump(R, open('/tmp/sqz4.pkl', 'wb'))
    print('угод за входами:', R.groupby('entry').size().to_dict(), '| межа навчання/перевірки:', pd.to_datetime(mid * 3600, unit='s'))
    print('покриття ознак:', {k: int(R[k].notna().sum()) for k in FEATS})

    def st(Z, col='pn0'):
        return Z[col].mean() * 100 if len(Z) else np.nan

    out = []
    for en in ENTRIES:
        Z = R[R.entry == en]; T, V = Z[Z.tr], Z[~Z.tr]
        print('\n%s: без фільтра — навчання %d угод %+.1f%% | перевірка %d угод %+.1f%% (песим. %+.1f%%, тейк −50%%: %+.1f%%) | ліквідацій %d%% / %d%%'
              % (en, len(T), st(T), len(V), st(V), st(V, 'pn1'), st(V, 'pn50'), (T.kind0 == -1).mean() * 100, (V.kind0 == -1).mean() * 100))
        cand = []
        for f in FEATS:
            md = T[f].median()
            if not np.isfinite(md):
                continue
            for d in ('>', '<='):
                kt = T[(T[f] > md) if d == '>' else (T[f] <= md)]
                if len(kt) >= 12:
                    cand.append((st(kt), f, d, md, len(kt)))
        cand.sort(key=lambda x: -x[0])
        for k, (m_tr, f, d, md, ntr) in enumerate(cand[:3]):
            kv = V[(V[f] > md) if d == '>' else (V[f] <= md)]
            ok = len(kv) >= 12 and st(kv) > 0 and st(kv) > st(V) and st(kv, 'pn1') > 0
            print('  #%d %s %s %.4g: навчання %d угод %+.1f%% | ПЕРЕВІРКА %d угод %+.1f%% (песим. %+.1f%%, тейк −50%%: %+.1f%%), ліквідацій %d%% → %s'
                  % (k + 1, FEATS[f], d, md, ntr, m_tr, len(kv), st(kv), st(kv, 'pn1'), st(kv, 'pn50'), (kv.kind0 == -1).mean() * 100 if len(kv) else 0, 'ЗАРАХОВАНО' if ok else 'не зараховано'))
            out.append((en, f, d, md, ntr, m_tr, len(kv), st(kv), ok))
        print('  усі фільтри (навчання → перевірка):')
        for m_tr, f, d, md, ntr in cand:
            kv = V[(V[f] > md) if d == '>' else (V[f] <= md)]
            print('    %-30s %-2s %-9.4g навч. %2d %+6.1f%% → перев. %2d %+6.1f%%' % (FEATS[f], d, md, ntr, m_tr, len(kv), st(kv)))
        # пари — описово
        best = None
        for (a1, f1, d1, m1, _), (a2, f2, d2, m2, _) in itertools.combinations(cand, 2):
            if f1 == f2:
                continue
            sel = lambda X: X[((X[f1] > m1) if d1 == '>' else (X[f1] <= m1)) & ((X[f2] > m2) if d2 == '>' else (X[f2] <= m2))]
            kt = sel(T)
            if len(kt) >= 8 and (best is None or st(kt) > best[0]):
                best = (st(kt), f1, d1, m1, f2, d2, m2, len(kt), sel(V))
        if best:
            print('  найкраща пара на навчанні (описово): %s %s %.4g + %s %s %.4g — навч. %d угод %+.1f%% → перев. %d угод %+.1f%%'
                  % (FEATS[best[1]], best[2], best[3], FEATS[best[4]], best[5], best[6], best[7], best[0], len(best[8]), st(best[8])))
    pickle.dump(dict(R=R, out=out), open('/tmp/sqz4.pkl', 'wb'))


if __name__ == '__main__':
    main()
