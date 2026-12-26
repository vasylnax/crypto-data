"""ENT (HYPOTHESES.md 26.12.2026): «сильніший пакет» — лише найсильніші сигнали кожного правила або більша сума на сильніші.
ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/ent_run.py     (потрібні /tmp/bth_*, панель ws2 і /tmp/ws3/rob_c.pkl — як для b13_run)
Крок 1: чи ділить ознака сили угоди правила (третини; межі — лише з навчання). Крок 2: пакети P0 / P1a / P1b / P1x / P2 у доларах із місцями."""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, rob_run as RB, ws2_search as W

MIX = dict(L1=(750, 8), LF=(150, 16), PS=(550, 10)); BUD = 12900
D = lambda y, m: int(pd.Timestamp(y, m, 1).timestamp() // 3600); PER = [(D(2023, 11), D(2024, 11), 12), (D(2024, 11), D(2025, 11), 12), (D(2025, 11), D(2027, 1), 13.2)]
FEATS = {'PS': [('dtop24', 1, 'топ-трейдери додали лонгів'), ('snet24', -1, 'продаж на споті'), ('npump90', 1, 'кількість пампів')],
         'LF': [('fsum168', 1, 'фандинг за 7 діб'), ('loi', -1, 'менший OI'), ('lcap', -1, 'менша капіталізація')]}
T_NEED = 2.7


def tw(v, w):
    v = np.asarray(v, float); q = pd.DataFrame({'v': v - v.mean(), 'w': np.asarray(w)}).groupby('w').v.sum().values
    return v.mean() / max(np.sqrt((q ** 2).sum()) / len(v), 1e-12)


def tdiff(a, wa, b, wb):
    """t різниці середніх двох груп, згуртовано за тижнем входу."""
    d = np.mean(a) - np.mean(b); va = pd.DataFrame({'v': np.asarray(a) - np.mean(a), 'w': wa}).groupby('w').v.sum().values; vb = pd.DataFrame({'v': np.asarray(b) - np.mean(b), 'w': wb}).groupby('w').v.sum().values
    se = np.sqrt((va ** 2).sum() / len(a) ** 2 + (vb ** 2).sum() / len(b) ** 2)
    return d, d / max(se, 1e-12)


def prep():
    C = RB.cands().reset_index(drop=True); SUP = S.supply_hist(); dil = np.full(len(C), np.nan); d = (C.t.values // 24).astype(int)
    for s, ix in C[C.k == 'LF'].groupby('s').groups.items():
        sup = SUP.get(s)
        if sup is None or not len(sup):
            continue
        sv = sup.reindex(range(int(sup.index.min()), int(sup.index.max()) + 1)).ffill(limit=5); ix = np.asarray(ix); a = sv.reindex(d[ix] - 1).values; b = sv.reindex(d[ix] - 91).values; dil[ix] = np.where((a > 0) & (b > 0), a / b - 1, np.nan)
    C = C[~((C.k.values == 'LF') & (dil >= .109))].reset_index(drop=True)
    C = C[C.k.isin(['L1', 'LF', 'PS'])].reset_index(drop=True)
    X, O, ci, t, yr, tr, te, tix, base = W.prep(); names = np.array(S.all_names())
    key = pd.Series(np.arange(len(t)), index=pd.MultiIndex.from_arrays([names[ci], t.astype(np.int64)]))
    key = key[~key.index.duplicated()]
    for k, fl in FEATS.items():
        m = (C.k == k).values; ix = key.reindex(pd.MultiIndex.from_arrays([C.s.values[m], C.t.values[m].astype(np.int64)])).values
        for f, sg, _ in fl:
            v = np.full(len(C), np.nan); ok = np.isfinite(ix); vv = np.full(m.sum(), np.nan); vv[ok] = np.asarray(X[f], float)[ix[ok].astype(int)] * sg; v[m] = vv; C[k + ':' + f] = v
    lo = np.full(len(C), np.nan)
    for s, g in C[C.k == 'L1'].groupby('s'):
        df = S.load_st(s)
        if df is None:
            continue
        c = df.c
        for i, t0 in zip(g.index, g.t.values):
            w = c.loc[t0 - 2160:t0].values; w = w[np.isfinite(w) & (w > 0)]
            if len(w) and t0 in c.index and np.isfinite(c.loc[t0]):
                lo[i] = c.loc[t0] / w.min() - 1
    C['L1:lo90r'] = lo
    return C


def solo(C, k):
    """Угоди правила без обмеження місць (лише перерва 168 год по монеті), з ознаками."""
    old = RB.CFG[k]['slots']; RB.CFG[k]['slots'] = 10 ** 6; T, _ = RB.run(C, [k], (), 0); RB.CFG[k]['slots'] = old
    return T.merge(C[C.k == k].drop_duplicates(['s', 't']), on=['k', 's', 't', 'tx', 'r'], how='left')


def step1(C):
    passed = {}
    print('КРОК 1 — ознаки сили (угоди без місць; навчання = входи до 01.11.2025)')
    for k, fl in (('L1', [('lo90r', 1, 'відстань від дна 90 діб')]), ('PS', FEATS['PS']), ('LF', FEATS['LF'])):
        T = solo(C, k); trn = T.t.values < S.T_L; wk = T.t.values // 168
        print('  %s: угод %d (навчання %d, останній рік %d), на угоду %+.2f%% / %+.2f%%, на місяць %.1f' % (k, len(T), trn.sum(), (~trn).sum(), 100 * T.r[trn].mean(), 100 * T.r[~trn].mean(), len(T) / 38))
        best = None
        for f, sg, lab in fl:
            v = T[k + ':' + f].values; ok = np.isfinite(v)
            if k == 'L1':
                q1, q2 = 0.89, 1.32
            else:
                q1, q2 = np.quantile(v[ok & trn], [1 / 3, 2 / 3])
            lo_, hi_ = ok & (v < q1), ok & (v >= q2); mid = ok & ~lo_ & ~hi_
            if f == fl[0][0]:
                first = (f, q1, q2, 0.0)
            if hi_.sum() < 20 or lo_.sum() < 20:
                print('    %-28s замало угод у третинах' % lab); continue
            d, t = tdiff(T.r[hi_].values, wk[hi_], T.r[lo_].values, wk[lo_])
            dtr = T.r[hi_ & trn].mean() - T.r[lo_ & trn].mean(); dte = T.r[hi_ & ~trn].mean() - T.r[lo_ & ~trn].mean()
            ok_ = np.sign(dtr) == np.sign(dte) and abs(t) >= (2.0 if k == 'L1' else T_NEED) and d > 0
            print('    %-28s третини (слабка / середня / сильна): %+.2f%% / %+.2f%% / %+.2f%% на угоду (угод %d / %d / %d; плюсових %.0f / %.0f / %.0f%%); сильна − слабка %+.2f в.п., t %+.1f; навчання %+.2f, останній рік %+.2f → %s' % (
                lab, 100 * T.r[lo_].mean(), 100 * T.r[mid].mean(), 100 * T.r[hi_].mean(), lo_.sum(), mid.sum(), hi_.sum(), 100 * (T.r[lo_] > 0).mean(), 100 * (T.r[mid] > 0).mean(), 100 * (T.r[hi_] > 0).mean(), 100 * d, t, 100 * dtr, 100 * dte, 'ЗАРАХОВАНО' if ok_ else 'ні'))
            if ok_ and (best is None or abs(t) > best[3]):
                best = (f, q1, q2, abs(t))
        passed[k] = (best, first)
    return passed


def ev(C, mix):
    """Як b20_run.ev, але сума угоди = сума правила × C.m (множник на угоду)."""
    for k, (usd, slots) in mix.items():
        RB.CFG[k]['usd'] = usd; RB.CFG[k]['slots'] = slots
    use = [k for k in RB.PRIO if k in mix]; res = []; M = C.drop_duplicates(['k', 's', 't']).set_index(['k', 's', 't']).m
    for sd in range(5):
        T, _ = RB.run(C, use, ('L1', 'LF'), sd); T = T.copy(); T['m'] = M.reindex(pd.MultiIndex.from_arrays([T.k, T.s, T.t])).values
        size = T.k.map(lambda k: RB.CFG[k]['usd']).values * T.m.values; pen = np.where(T.k.values == 'L1', .003 * np.maximum(size - 750, 0) / 750, 0.0)
        T['usd'] = (T.r.values - pen) * size; T['mar'] = size / T.k.map(lambda k: RB.CFG[k]['lev']).values
        mon = T.groupby(pd.to_datetime(T.tx * 3600, unit='s').dt.to_period('M')).usd.sum(); mon = mon.reindex(pd.period_range(mon.index.min(), mon.index.max(), freq='M'), fill_value=0.0)
        eq = T.sort_values('tx').usd.cumsum().values; dd = (np.maximum.accumulate(eq) - eq).max()
        e = pd.concat([pd.Series(T.mar.values, index=T.t.values), pd.Series(-T.mar.values, index=T.tx.values)]).sort_index(kind='stable').groupby(level=0).sum().cumsum()
        mh = e.reindex(np.arange(T.t.min(), T.tx.max() + 1)).ffill().fillna(0).values; yr = [T[(T.t >= a) & (T.t < b)].usd.sum() / n for a, b, n in PER]
        trn = T.t.values < S.T_L
        res.append([T.usd.sum(), T.usd[trn].sum(), T.usd[~trn].sum(), *yr, mon.min(), dd, mh.max(), np.sort(mon.values)[:3].mean(), (mon > 0).mean() * 100, len(T)] + [T[T.k == k].usd.sum() for k in ('L1', 'LF', 'PS')] + [(T.k == k).sum() for k in ('L1', 'LF', 'PS')])
    return np.median(np.array(res), 0)


def third(C, k, f, q1, q2):
    v = C[k + ':' + f].values; m = (C.k == k).values
    return m & np.isfinite(v) & (v >= q2), m & np.isfinite(v) & (v < q1), m


def main():
    assert S.CG3
    C = prep(); C['m'] = 1.0
    print('кандидатів:', {k: int((C.k == k).sum()) for k in ('L1', 'LF', 'PS')}, '| без ознаки:', {k: int(np.isnan(C[c].values[(C.k == k).values]).sum()) for k, c in (('L1', 'L1:lo90r'), ('PS', 'PS:dtop24'), ('LF', 'LF:fsum168'))})
    P = step1(C)
    print('\nКРОК 2 — пакети в доларах із місцями (рахунок $%d; медіана 5 прогонів)' % BUD)
    V = [('P0 чинний набір', C, MIX)]
    has = [k for k in ('L1', 'PS', 'LF') if P[k][0]]
    print('правила із зарахованою ознакою сили:', {k: P[k][0][0] for k in has} or 'немає')
    if has:
        keep = np.ones(len(C), bool); Cm = C.copy(); mix2 = dict(MIX)
        for k in has:
            f, q1, q2, _ = P[k][0]; hi, lo, m = third(C, k, f, q1, q2); keep &= ~m | hi; Cm.loc[hi, 'm'] = 1.5; Cm.loc[lo, 'm'] = 0.5; mix2[k] = (MIX[k][0] * 2, MIX[k][1])
        V += [('P1a лише сильна третина (%s), суми ті самі' % '+'.join(has), C[keep].reset_index(drop=True), MIX), ('P1b лише сильна третина (%s), суми × 2' % '+'.join(has), C[keep].reset_index(drop=True), mix2),
              ('P2 усі сигнали, сума ×0.5 / ×1 / ×1.5 (%s)' % '+'.join(has), Cm, MIX)]
    keep = np.ones(len(C), bool)
    for k in ('L1', 'PS', 'LF'):
        f, q1, q2, _ = P[k][0] or P[k][1]; hi, lo, m = third(C, k, f, q1, q2); keep &= ~m | hi
    V.append(('P1x УСІ три правила — лише сильна третина, суми × 2 (варіант користувача)', C[keep].reset_index(drop=True), {k: (u * 2, s) for k, (u, s) in MIX.items()}))
    V.append(('P1y УСІ три правила — лише сильна третина, суми ті самі', C[keep].reset_index(drop=True), MIX))
    base = None
    for lab, Cv, mix in V:
        m = ev(Cv, mix)
        if base is None:
            base = m
        better = m[1] > base[1] and m[2] > base[2] and m[0] / m[7] >= base[0] / base[7] and m[6] >= base[6] * 1.2 and m[8] <= 0.9 * BUD
        print('%s\n      разом %+.0f$ (навчання %+.0f, останній рік %+.0f) | $/міс %+.0f / %+.0f / %+.0f | найгірший місяць %+.0f | просадка $%.0f | $/просадка %.1f | пік застави $%.0f (%.0f%%) | угод %d (L1 %d, LF %d, PS %d) | внесок L1 %+.0f, LF %+.0f, PS %+.0f%s' % (
            lab, m[0], m[1], m[2], m[3], m[4], m[5], m[6], m[7], m[0] / m[7], m[8], 100 * m[8] / BUD, m[11], m[15], m[16], m[17], m[12], m[13], m[14], '' if lab.startswith('P0') else (' → КРАЩИЙ за P0' if better else ' → не кращий за P0')))


if __name__ == '__main__':
    main()
