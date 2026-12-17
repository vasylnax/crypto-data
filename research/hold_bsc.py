"""HOLD-BSC (HYPOTHESES.md 17.12.2026 19:25, записано до збору): (A1) шорт H25 на рядках BNB Chain без зміни порогів; (A2) два передвісники стопа LF
на BNB Chain; (C) ознаки складу власників перед сигналом L1 (лише BNB Chain) і, якщо є підтверджена, перевірка з місцями.
ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/hold_bsc.py        (HOLD_BSC_DRY=1 — перевірка коду: результати BNB Chain перемішано випадково)"""
import os, sys, pickle, math, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
from datetime import datetime, timedelta, timezone
import numpy as np, pandas as pd
import st_lib as S, ws2_search as W, rob_run as RB, lstop6_run as L6, hold2_build as H2

DRY = bool(os.environ.get('HOLD_BSC_DRY')); RNG = np.random.default_rng(7)
mix = (lambda v: RNG.permutation(np.asarray(v))) if DRY else (lambda v: np.asarray(v))


def welch(a, b):
    a = np.asarray(a, float); b = np.asarray(b, float)
    if len(a) < 3 or len(b) < 3:
        return float('nan')
    se = math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b)); return float((a.mean() - b.mean()) / se) if se > 0 else float('nan')


def zprop(k1, n1, k2, n2):
    if min(n1, n2) < 5:
        return float('nan')
    p = (k1 + k2) / (n1 + n2); se = math.sqrt(p * (1 - p) * (1 / n1 + 1 / n2)); return (k1 / n1 - k2 / n2) / se if se > 0 else float('nan')


def a1():
    print('\n=== (A1) H25 на BNB Chain: «топи лонг/шорт позицій >= 1.9» і «частка 10 найбільших без мітки за місяць >= +1.058 пп», шорт, стоп 30 / тейк 30 / 30 діб')
    P = pickle.load(open('/tmp/ws3/hold.pkl', 'rb')); r = P['sel'][24]; rule = [P['C'][a] for a in r['rule']]; e = r['e']; assert r['side'] == -1 and [x[0] for x in rule] == ['toppos', 'd_whale'], rule
    W.NEW = []; X, O, ci, t, yr, tr, te, tix, base = W.prep(); Z = np.load('/tmp/ws3/hold2.npz'); net = Z['net']; full = tr | te; Os = O[-1][:, e].astype(float); Bs = base[-1][:, e]
    print('вихід:', S.exit_names(-1)[e], '| пороги:', [(f, op, round(float(th), 5)) for f, op, th in rule])

    def ev(lab, bm, tmid, shuffle=False):
        m = bm.copy()
        for f, op, th in rule:
            x = X[f] if f in X else Z[f]; m &= (np.nan_to_num(x, nan=np.inf) <= th) if op == '<=' else (np.nan_to_num(x, nan=-np.inf) >= th)
        idx = S.dedup_rows(ci, t, np.flatnonzero(m), 168); v = Os[idx]; x = v - Bs[tix[idx]]
        if shuffle:
            p = RNG.permutation(len(v)); v = v[p]; x = x[p]
        n = len(v)
        if n < 6:
            print('%-44s n %d — замало' % (lab, n)); return None
        h1 = v[t[idx] < tmid]; h2 = v[t[idx] >= tmid]; tx = S.tweek(x, t[idx])
        print('%-44s n %3d, монет %2d | на угоду %+.2f%% | надлишок над базою %+.2f в.п. (t %.1f) | половини %+.2f%% (n %d) / %+.2f%% (n %d) | стопів %.0f%%, плюсових %.0f%%' % (
            lab, n, len(np.unique(ci[idx])), v.mean() * 100, x.mean() * 100, tx, h1.mean() * 100 if len(h1) else float('nan'), len(h1), h2.mean() * 100 if len(h2) else float('nan'), len(h2), (v <= -.28).mean() * 100, (v > 0).mean() * 100))
        return dict(n=n, m=v.mean(), x=x.mean(), tx=tx, h1=h1.mean() if len(h1) else np.nan, h2=h2.mean() if len(h2) else np.nan)

    tm_e = int(np.median(np.unique(t[te]))); ev('Ethereum, останній рік (має збігтися з ws_test №25)', te & (net == 1), tm_e); ev('Ethereum, навчання', tr & (net == 1), int(np.median(np.unique(t[tr]))))
    bm = full & (net == 2) & np.isfinite(Z['d_whale']); tm_b = int(np.median(np.unique(t[bm]))); print('BNB Chain: рядків із даними %d, монет %d, середина періоду %s' % (bm.sum(), len(np.unique(ci[bm])), pd.to_datetime(tm_b * 3600, unit='s').strftime('%d.%m.%Y')))
    s = ev('BNB Chain, весь період' + (' [ПЕРЕМІШАНО]' if DRY else ''), bm, tm_b, shuffle=DRY)
    ok = bool(s and s['x'] >= .015 and s['tx'] >= 2 and s['h1'] > 0 and s['h2'] > 0)
    print('→ A1: %s (умова: надлишок >= +1.5 в.п., t >= 2.0, обидві половини в плюсі)' % ('ПОВТОРИЛОСЬ' if ok else 'НЕ повторилось')); return ok


def a2():
    print('\n=== (A2) LF на BNB Chain: два передвісники стопа з порогами Ethereum')
    C = RB.cands(); C = C[C.k == 'LF'].copy(); X, OL, OS, ci, t = W.load(); del OL, OS, X; Z = np.load('/tmp/ws3/hold2.npz'); names = S.all_names(); pos = {s: i for i, s in enumerate(names)}
    a_ = np.searchsorted(ci, np.arange(len(names)), 'left'); b_ = np.searchsorted(ci, np.arange(len(names)), 'right'); cex = np.full(len(C), np.nan); top1 = np.full(len(C), np.nan); net = np.zeros(len(C), int)
    for k, (s, tt) in enumerate(zip(C.s.values, C.t.values)):
        c = pos[s]; j = a_[c] + np.searchsorted(t[a_[c]:b_[c]], tt, 'right') - 1
        if j >= a_[c]:
            cex[k] = Z['cex'][j]; top1[k] = Z['top1'][j]; net[k] = Z['net'][j]
    C['cex'] = cex; C['top1'] = top1; C['net'] = net; res = []
    for lab, nn in (('Ethereum (для порівняння)', 1), ('BNB Chain' + (' [ПЕРЕМІШАНО]' if DRY else ''), 2)):
        g = C[(C.net == nn) & np.isfinite(C.cex)]; r = mix(g.r.values) if nn == 2 else g.r.values; stop = r <= -.45; take = r >= .9; print('%s: сигналів LF з даними %d, монет %d, стопів %.0f%%, тейків %.0f%%' % (lab, len(g), g.s.nunique(), stop.mean() * 100 if len(g) else 0, take.mean() * 100 if len(g) else 0))
        for nm, bad, good in (('на біржах < 0.126 проти >= 0.23', g.cex.values < .126, g.cex.values >= .23), ('найбільша адреса > 0.344 проти <= 0.206', g.top1.values > .344, g.top1.values <= .206)):
            z = zprop(stop[bad].sum(), bad.sum(), stop[good].sum(), good.sum())
            print('   %-42s стопів %4.0f%% (n %3d) проти %4.0f%% (n %3d), t %.1f | тейків %4.0f%% проти %4.0f%% | на сигнал %+5.1f%% проти %+5.1f%%' % (
                nm, stop[bad].mean() * 100 if bad.any() else float('nan'), bad.sum(), stop[good].mean() * 100 if good.any() else float('nan'), good.sum(), z, take[bad].mean() * 100 if bad.any() else float('nan'),
                take[good].mean() * 100 if good.any() else float('nan'), r[bad].mean() * 100 if bad.any() else float('nan'), r[good].mean() * 100 if good.any() else float('nan')))
            if nn == 2:
                res.append(bool(z >= 2))
    print('→ A2: на біржах мало — %s; усе в одного — %s (умова: частка стопів вища, t >= 2.0)' % tuple('ПОВТОРИЛОСЬ' if x else 'НЕ повторилось' for x in res)); return res


def c_l1():
    print('\n=== (C) L1: склад власників перед сигналом, лише BNB Chain; результат — $ угоди зі стопом 34% на $750, без місць')
    LAB = pickle.load(open('/tmp/hold/labels_raw.pkl', 'rb')); D = pickle.load(open('/tmp/hold/bsc_raw.pkl', 'rb'))['D']; REC = pickle.load(open('/tmp/ws3/lstop6_rec.pkl', 'rb')); names = S.all_names(); rows = []
    day = lambda h: datetime.fromtimestamp(int(h) * 3600, timezone.utc).date()
    for k, r in enumerate(REC):
        s = names[r['ci']]
        if s not in D:
            continue
        d = day(r['t']); f = [H2.rec_feat(D[s].get((d - timedelta(days=x)).isoformat()) or {}, LAB) for x in (1, 8, 31)]
        if f[0] is None:
            continue
        pnl, tx, why = L6.sim(r, L6.BST); row = dict(k=k, s=s, t=int(r['t']), ci=int(r['ci']), pnl=pnl, tx=tx, why=why, top10=f[0]['top10'], top1=f[0]['top1'], cex=f[0]['cex'])
        for tag, p in (('7', f[1]), ('30', f[2])):
            dl = H2.delta(f[0], p) if p is not None else dict(d_cex=np.nan, d_whale=np.nan, newbig=np.nan)
            row.update({'d_cex' + tag: dl['d_cex'], 'd_whale' + tag: dl['d_whale'], 'newbig' + tag: dl['newbig']})
        rows.append(row)
    T = pd.DataFrame(rows).sort_values('t').reset_index(drop=True); nb = sum(1 for r in REC if names[r['ci']] in D)
    if DRY:
        p = RNG.permutation(len(T)); T['pnl'] = T.pnl.values[p]; T['why'] = T.why.values[p]
    h = len(T) // 2; T['half'] = (np.arange(len(T)) >= h).astype(int); tsplit = int(T.t.values[h]) if len(T) else 0
    print('сигналів L1 на монетах BNB Chain %d, з даними про власників за день до сигналу %d, монет %d; половини: до %s — %d, після — %d%s' % (
        nb, len(T), T.s.nunique(), pd.to_datetime(tsplit * 3600, unit='s').strftime('%d.%m.%Y'), h, len(T) - h, ' [ПЕРЕМІШАНО]' if DRY else ''))
    for hh in (0, 1):
        g = T[T.half == hh]; print('  половина %d: на сигнал %+.0f$, стопів %.0f%%, тейків %.0f%%' % (hh + 1, g.pnl.mean(), (g.why == 'стоп').mean() * 100, (g.why == 'тейк').mean() * 100))
    FE = (('top10', 'частка 10 найбільших'), ('top1', 'частка найбільшої адреси'), ('cex', 'частка на біржах'), ('d_cex7', 'зміна частки бірж за 7 днів'), ('d_whale7', 'зміна частки великих без мітки за 7 днів'),
          ('newbig7', 'нових серед 20 найбільших за 7 днів'), ('d_cex30', 'зміна частки бірж за 30 днів'), ('d_whale30', 'зміна частки великих без мітки за 30 днів'), ('newbig30', 'нових серед 20 найбільших за 30 днів'))
    conf = []
    for f, nm in FE:
        g1 = T[(T.half == 0) & np.isfinite(T[f])]; g2 = T[(T.half == 1) & np.isfinite(T[f])]
        if len(g1) < 15 or len(g2) < 15:
            print('%-44s замало даних (%d / %d)' % (nm, len(g1), len(g2))); continue
        q1, q2 = np.quantile(g1[f].values, [1 / 3, 2 / 3])
        if q1 == q2:                                        # дискретна ознака: нижня група «<= порога», верхня «> порога»
            lo = lambda g: g[f].values <= q1; hi = lambda g: g[f].values > q1
        else:
            lo = lambda g: g[f].values <= q1; hi = lambda g: g[f].values >= q2
        out = []
        for g in (g1, g2):
            a = g[hi(g)]; b = g[lo(g)]; out.append((welch(a.pnl.values, b.pnl.values), len(b), b.pnl.mean() if len(b) else np.nan, (b.why == 'стоп').mean() * 100 if len(b) else np.nan, (b.why == 'тейк').mean() * 100 if len(b) else np.nan,
                                                    len(a), a.pnl.mean() if len(a) else np.nan, (a.why == 'стоп').mean() * 100 if len(a) else np.nan, (a.why == 'тейк').mean() * 100 if len(a) else np.nan))
        sel = abs(out[0][0]) >= 2; ok = bool(sel and np.sign(out[1][0]) == np.sign(out[0][0]) and abs(out[1][0]) >= 2)
        print('%-44s пороги %.4f / %.4f' % (nm, q1, q2))
        for hh, o in enumerate(out):
            print('    половина %d: нижня третина n %2d, %+5.0f$ (стопів %3.0f%%, тейків %3.0f%%) | верхня n %2d, %+5.0f$ (стопів %3.0f%%, тейків %3.0f%%) | t різниці %+.1f%s' % (
                hh + 1, o[1], o[2], o[3], o[4], o[5], o[6], o[7], o[8], o[0], ('  ← відібрана' if sel else '') if hh == 0 else ('  ← ПІДТВЕРДЖЕНА' if ok else '')))
        if ok:
            conf.append((f, nm, q1, q2, np.sign(out[0][0])))
    print('→ C: відібраних у першій половині й підтверджених у другій: %d %s' % (len(conf), [c[1] for c in conf]))
    if conf and not DRY:                                    # перевірка з місцями: L1 8 × $750 як зараз проти пропуску сигналів із «поганої» третини
        ALL = [(r['t'], r['ci'], *L6.sim(r, L6.BST)[:2], k) for k, r in enumerate(REC)]; spl = S.T_L; base = L6.stat(L6.slots(ALL), spl)
        print('  з місцями, як зараз: до 01.11.2025 %+.0f$, після %+.0f$, просадка $%.0f, угод %d' % base)
        for f, nm, q1, q2, sg in conf:
            badk = set(T[(T[f].values <= q1) if sg > 0 else ((T[f].values >= q2) if q1 != q2 else (T[f].values > q1))].k.values)
            v = L6.stat(L6.slots([x for x in ALL if x[4] not in badk]), spl)
            print('  без «%s» у поганій третині (пропущено сигналів %d): до %+.0f$, після %+.0f$, просадка $%.0f, угод %d → %s' % (nm, len(badk), *v, 'ЗАРАХОВАНО' if v[0] > base[0] and v[1] > base[1] and v[2] <= base[2] else 'ні'))
    return conf


if __name__ == '__main__':
    assert S.CG3
    meta = pickle.load(open('/tmp/hold/bsc_raw.pkl', 'rb'))
    if not meta['complete'] and not DRY:
        print('дані BNB Chain ще не повні — справжній розрахунок лише після всіх шести частин (перевірка коду: HOLD_BSC_DRY=1)'); sys.exit(1)
    which = sys.argv[1:] or ['a1', 'a2', 'c']
    if 'a1' in which:
        a1()
    if 'a2' in which:
        a2()
    if 'c' in which:
        c_l1()
