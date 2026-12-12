"""LSTOP6 (HYPOTHESES.md 12.12.2026): глибша перевірка стопа L1 «на 2% нижче ліквідації плеча 3 від полиці після вершини»:
анатомія приросту (попарно, за роками, плацебо), що відбувається на полиці (OI, спот, потоки), інші точки відліку біля вершини.
ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/lstop6_run.py"""
import os, sys, pickle, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, l1a_run as A, cgx_run as G

USD, BST, HOLD, BUF, LO, HI, BIG = 750.0, .34, 720, .98, .15, .45, 10 ** 9
FEAT = dict(doi_stall='зміна OI за 12 год полиці', doi_top='зміна OI від «24 год до вершини» до кінця полиці', doi_after='зміна OI від полиці до входу', spot_share='частка споту в обсязі на полиці',
            snet='чистий потік споту на полиці', fnet='чистий потік фʼючерсу на полиці', crowd='натовп на кінець полиці', toppos='позиції топів на кінець полиці', fund='фандинг за полицю, %',
            age='годин від полиці до входу', rel_top='полиця відносно вершини')


def sim(r, s):
    e = r['e']; L = r['Ls']; ok = L > 0; ms = ok & (L <= e * (1 - s)); mt = ok & (r['Hs'] >= 2 * e); js = int(ms.argmax()) if ms.any() else BIG; jt = int(mt.argmax()) if mt.any() else BIG
    if js < BIG and js <= jt:
        j, px, why = js, e * (1 - s), 'стоп'
    elif jt < BIG:
        j, px, why = jt, 2 * e, 'тейк'
    else:
        j, px, why = r['n'] - 1, r['cend'], 'час'
    return USD * (px / e - 1) - S.COST * USD - USD * r['Pd'][j] - (S.SLIP * USD if why == 'стоп' else 0), r['ti'] + j + 1, why


def depth(r, anchor, k):
    return float(np.clip(1 - anchor * k * BUF / r['e'], LO, HI)) if np.isfinite(anchor) else BST


def slots(rows):
    """rows: (t, ci, pnl, час виходу, номер сигналу). Повертає взяті угоди."""
    op = []; tk = []
    for t, ci, pnl, e, k in sorted(rows):
        op = [(ee, cc) for ee, cc in op if ee > t]
        if len(op) >= 8 or any(cc == ci for ee, cc in op):
            continue
        op.append((e, ci)); tk.append((t, pnl, e, k))
    return np.array(tk, float)


def stat(a, split):
    h2 = a[:, 0] >= split; o = np.argsort(a[:, 2]); eq = np.cumsum(a[o, 1]); return a[~h2, 1].sum(), a[h2, 1].sum(), (np.maximum.accumulate(np.r_[0, eq]) - np.r_[0, eq]).max(), len(a)


def run(REC, dep):
    return slots([(r['t'], r['ci'], *sim(r, d)[:2], k) for k, (r, d) in enumerate(zip(REC, dep))])


def build():
    H = A.load(); E = A.ev_bot(H, A.mask(H, om=.4)); names = S.all_names(); REC = []
    for ci, g in E.groupby('ci'):
        df = S.load_st(names[ci]); df = df.loc[:df.c.last_valid_index()]; h, l, c, oi, qv, fnet, sqv, snet, crowd, toppos = (df[x].values.astype(float) for x in ('h', 'l', 'c', 'oi', 'qv', 'fnet', 'sqv', 'snet', 'crowd', 'toppos'))
        fr = np.nan_to_num(df.fr.values.astype(float)); P = np.cumsum(fr); t0 = int(df.index[0]); n = len(c)
        for t in g.t.values:
            i = int(t) - t0
            if i + 3 >= n or i < 200 or not (c[i] > 0):
                continue
            e = c[i]; end = min(i + HOLD, n - 1); r = dict(t=int(t), ci=int(ci), e=e, ti=t0 + i, Ls=l[i + 1:end + 1].copy(), Hs=h[i + 1:end + 1].copy(), Pd=P[i + 1:end + 1] - P[i], cend=c[end], n=end - i)
            a = max(0, i - 719); it = a + int(np.nanargmax(h[a:i + 1])); top = h[it]; r['top'] = top; st = stoi = np.nan; js = -1
            for j in range(it + 1, i - 10):                                    # вікно j..j+11 закінчується не пізніше години сигналу
                m = np.nanmean(c[j:j + 12])
                if m > 0 and (np.nanmax(h[j:j + 12]) - np.nanmin(l[j:j + 12])) / m <= .08:
                    if js < 0:
                        st = float(m); js = j
                    if np.isfinite(oi[j + 11]) and np.isfinite(oi[j - 1]) and oi[j + 11] > oi[j - 1]:
                        stoi = float(m); break
            r['stall'] = st; r['stall_oi'] = stoi
            w0 = max(1, it - 24); w1 = min(i, it + 24); d = oi[w0:w1 + 1] - oi[w0 - 1:w1]; px = c[w0:w1 + 1]; ok = np.isfinite(d) & (d > 0) & np.isfinite(px) & (px > 0)
            r['oiw'] = float((d[ok] * px[ok]).sum() / d[ok].sum()) if ok.any() else np.nan; r['oimax'] = float(px[ok][d[ok].argmax()]) if ok.any() else np.nan
            if js >= 0:
                je = js + 11; sm = lambda x: np.nansum(x[js:je + 1]); b0 = oi[max(0, it - 24)]
                r['f'] = dict(doi_stall=oi[je] / oi[js - 1] - 1, doi_top=oi[je] / b0 - 1 if b0 > 0 else np.nan, doi_after=oi[i] / oi[je] - 1, spot_share=sm(sqv) / sm(qv) if sm(qv) > 0 else np.nan,
                              snet=sm(snet) / sm(sqv) if sm(sqv) > 0 else np.nan, fnet=sm(fnet) / sm(qv) if sm(qv) > 0 else np.nan, crowd=crowd[je], toppos=toppos[je], fund=fr[js:je + 1].sum() * 100, age=float(i - je), rel_top=st / top - 1)
            REC.append(r)
    return REC


if __name__ == '__main__':
    assert S.CG3
    fn = '/tmp/ws3/lstop6_rec.pkl'
    if os.path.exists(fn):
        REC = pickle.load(open(fn, 'rb'))
    else:
        REC = build(); pickle.dump(REC, open(fn, 'wb'))
    n = len(REC); T = np.array([r['t'] for r in REC]); split = int(np.median(T)); base = [BST] * n; dM = [depth(r, r['stall'], .70) for r in REC]; has = np.array([np.isfinite(r['stall']) for r in REC])
    aB = run(REC, base); aM = run(REC, dM); sB = stat(aB, split); sM = stat(aM, split)
    print('сигналів %d, із полицею %d (%.0f%%)' % (n, has.sum(), has.mean() * 100)); print('з місцями: база 34%%: угод %d, $ %+.0f / %+.0f, просадка $%.0f | М: угод %d, $ %+.0f / %+.0f, просадка $%.0f' % (sB[3], *sB[:3], sM[3], *sM[:3]))

    print('\n=== 1а. Попарно на сигналах із полицею (без місць) ===')
    pb = np.array([sim(r, BST)[0] for r in REC]); wb = np.array([sim(r, BST)[2] for r in REC]); pm = np.array([sim(r, d)[0] for r, d in zip(REC, dM)]); wm = np.array([sim(r, d)[2] for r, d in zip(REC, dM)]); dd = np.array(dM); df_ = pm - pb
    for lab, m in (('усі з полицею', has), ('стоп М ближчий за 34%', has & (dd < BST - 1e-9)), ('стоп М дальший за 34%', has & (dd > BST + 1e-9))):
        print('  %-24s n %3d | на сигнал: база $%+6.1f, М $%+6.1f, різниця $%+6.1f (t по тижнях %+.2f) | глибина М: медіана %2.0f%% | стопів: база %2.0f%%, М %2.0f%%' % (
            lab, m.sum(), pb[m].mean(), pm[m].mean(), df_[m].mean(), S.tweek(df_[m], T[m]), np.median(dd[m]) * 100, (wb[m] == 'стоп').mean() * 100, (wm[m] == 'стоп').mean() * 100))
    for lab, half in (('перша половина', T < split), ('друга половина', T >= split)):
        m = has & half; print('  %-24s n %3d | різниця на сигнал $%+6.1f (t %+.2f)' % (lab, m.sum(), df_[m].mean(), S.tweek(df_[m], T[m])))
    x = has & (wb == 'стоп') & (wm != 'стоп'); y = has & (wb != 'стоп') & (wm == 'стоп'); z = has & (wb == 'стоп') & (wm == 'стоп')
    print('  вибило при 34%%, але не при М: %d угод → із них тейк %d, за часом %d; М дав на них у середньому $%+.0f проти $%+.0f' % (x.sum(), (wm[x] == 'тейк').sum(), (wm[x] == 'час').sum(), pm[x].mean() if x.any() else 0, pb[x].mean() if x.any() else 0))
    print('  вибило при М, але не при 34%%: %d угод → при 34%% із них тейк %d, за часом %d; М дав $%+.0f проти $%+.0f' % (y.sum(), (wb[y] == 'тейк').sum(), (wb[y] == 'час').sum(), pm[y].mean() if y.any() else 0, pb[y].mean() if y.any() else 0))
    print('  вибило в обох: %d угод; М $%+.0f проти $%+.0f (глибина М на них: медіана %.0f%%)' % (z.sum(), pm[z].mean(), pb[z].mean(), np.median(dd[z]) * 100))

    print('\n=== 1б. З місцями за календарними роками і кварталами ===')
    yr = lambda t: np.where(t < S.T_Y2, 0, np.where(t < S.T_L, 1, 2)); yb = yr(aB[:, 0]); ym = yr(aM[:, 0])
    print('  ' + ' | '.join('%d-й рік: база %3d угод $%+6.0f, М %3d угод $%+6.0f (%+5.0f)' % (k + 1, (yb == k).sum(), aB[yb == k, 1].sum(), (ym == k).sum(), aM[ym == k, 1].sum(), aM[ym == k, 1].sum() - aB[yb == k, 1].sum()) for k in range(3)))
    q = lambda a: pd.to_datetime(a[:, 0] * 3600, unit='s').to_period('Q').astype(str); QB = pd.Series(aB[:, 1]).groupby(np.asarray(q(aB))).agg(['sum', 'count']); QM = pd.Series(aM[:, 1]).groupby(np.asarray(q(aM))).sum()
    big = QB[QB['count'] >= 10].index; win = sum(QM.get(k, 0) >= QB.loc[k, 'sum'] for k in big); print('  кварталів із 10+ угодами %d, М не гірший у %d: ' % (len(big), win) + ', '.join('%s %+.0f' % (k[2:], QM.get(k, 0) - QB.loc[k, 'sum']) for k in big))

    print('\n=== 1в. Плацебо: ті самі глибини, перемішані між сигналами з полицею (300 разів) ===')
    rng = np.random.default_rng(0); ix = np.flatnonzero(has); ds = dd[ix]; PL = []
    for b in range(300):
        dep = dd.copy(); dep[ix] = ds[rng.permutation(len(ix))]; s_ = stat(run(REC, list(dep)), split); PL.append(s_[:3])
    PL = np.array(PL); tot = PL[:, 0] + PL[:, 1]; real = sM[0] + sM[1]
    print('  справжній М: $%+.0f (половини %+.0f / %+.0f) | перемішані: середнє $%+.0f, 5-й … 95-й відсоток $%+.0f … $%+.0f | місце справжнього: %.0f-й відсоток | перемішаних, кращих за базу в обох половинах: %.0f%%' % (
        real, sM[0], sM[1], tot.mean(), np.quantile(tot, .05), np.quantile(tot, .95), (tot < real).mean() * 100, ((PL[:, 0] > sB[0]) & (PL[:, 1] > sB[1])).mean() * 100))
    print('  для порівняння база 34%%: $%+.0f | перемішані в середньому за половинами: %+.0f / %+.0f, просадка $%.0f' % (sB[0] + sB[1], PL[:, 0].mean(), PL[:, 1].mean(), PL[:, 2].mean()))

    print('\n=== 2. Що відбувається на полиці і чи залежить від цього користь стопа М (різниця М − база на сигнал, $) ===')
    F = {k: np.array([r['f'][k] if 'f' in r else np.nan for r in REC], float) for k in FEAT}
    for k, nm in FEAT.items():
        x = F[k]; ok = has & np.isfinite(x); med = np.median(x[ok]); lo = ok & (x <= med); hi = ok & (x > med)
        _, tt = G.tdiff(df_, T, lo, hi); print('  %-50s медіана %8.3f | нижня половина: різниця $%+6.1f (база $%+6.1f) | верхня: різниця $%+6.1f (база $%+6.1f) | t різниці %+.2f%s' % (
            nm, med, df_[lo].mean(), pb[lo].mean(), df_[hi].mean(), pb[hi].mean(), tt, '  ← помітно' if abs(tt) >= 2.5 else ''))
    print('  середні на полиці: OI за 12 год полиці %+.1f%% (росте в %.0f%% випадків); від «24 год до вершини» до кінця полиці %+.0f%%; від полиці до входу %+.0f%%; частка споту %.0f%%; полиця нижче вершини на %.0f%%; від полиці до входу %.0f год (медіани)' % (
        np.nanmedian(F['doi_stall']) * 100, (F['doi_stall'][has] > 0).mean() * 100, np.nanmedian(F['doi_top']) * 100, np.nanmedian(F['doi_after']) * 100, np.nanmedian(F['spot_share']) * 100, -np.nanmedian(F['rel_top']) * 100, np.nanmedian(F['age'])))

    print('\n=== 3. Інші точки відліку біля вершини (з місцями; усі мінус 2%, глибина 15–45%, інакше 34%) ===')
    VAR = [('М: перша зупинка × 0.70', 'stall', .70)] + [('%s × %.2f' % (nm, k), key, k) for nm, key in (('вершина', 'top'), ('середня ціна приросту OI біля вершини', 'oiw'), ('година найбільшого приросту OI біля вершини', 'oimax')) for k in (.55, .62, .70)] + [('перша зупинка, де OI ріс × 0.70', 'stall_oi', .70)]
    for nm, key, k in VAR:
        dep = [depth(r, r[key], k) for r in REC]; a = run(REC, dep); s_ = stat(a, split); d_ = np.array(dep); hasv = np.array([np.isfinite(r[key]) for r in REC])
        ok = s_[0] > sB[0] and s_[1] > sB[1] and s_[2] <= 1.25 * sB[2]
        print('  %-46s угод %3d | $ %+6.0f / %+6.0f (до бази %+5.0f / %+5.0f) | просадка $%4.0f | точка є в %3.0f%% | глибина: медіана %2.0f%%, на 15%% — %2.0f%%, на 45%% — %2.0f%%%s' % (
            nm, s_[3], s_[0], s_[1], s_[0] - sB[0], s_[1] - sB[1], s_[2], hasv.mean() * 100, np.median(d_[hasv]) * 100, (d_[hasv] <= LO + 1e-4).mean() * 100, (d_[hasv] >= HI - 1e-4).mean() * 100, '  ← КРАЩЕ' if ok else ''))
