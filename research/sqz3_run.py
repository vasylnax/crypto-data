"""SQZ3 (HYPOTHESES.md 10.12.2026): шорт сквізу з ізольованою маржею (широкий стоп) і наскільки далі летить сквіз після входу."""
import glob, os, sys, pickle; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import numpy as np, pandas as pd
from numba import njit
import bth_lib as L
from search_run import DIRS, SKIP
from tt_run import TRADFI
from sqz_run import dense, smap, fuel, hourly, FEE

SAMPLES = [(1, os.path.join(HERE, 'replay', 'sqz_events.csv'), '/tmp/sqz'), (2, os.path.join(HERE, 'replay', 'sqz2_events.csv'), '/tmp/sqz2')]
STOPS = (1.0, 1.5, 2.0, 3.0); TPK = ('тейк 50', 'тейк 30', 'до 1.3×p0'); HOLDS = (24, 72, 168)


@njit
def sec_exit(H, Lo, C, a, b, st, tpl, pess):
    for k in range(a, b):
        if H[k] >= st:
            if pess:
                w = st * 1.003
                for q in range(k, min(k + 4, len(H))):
                    w = max(w, H[q])
                return w, -1, k
            return max(st * 1.003, C[k]), -1, k
        if Lo[k] <= tpl:
            return tpl, 1, k
    return C[b - 1], 2, b - 1


@njit
def hr_exit(o, h, l, c, a, b, st, tpl):
    for k in range(a, b + 1):
        if not (h[k] > 0):
            continue
        if h[k] >= st:
            return max(st * 1.003, o[k] if o[k] > 0 else st), -1, k
        if l[k] <= tpl:
            return (min(tpl, o[k]) if o[k] > 0 else tpl), 1, k
    q = b
    while q > a and not (c[q] > 0):
        q -= 1
    return c[q], 0, q


def funding(fr, te, tx):
    return float(fr[(fr.index * 3600 > te) & (fr.index * 3600 <= tx)].sum()) if len(fr) else 0.0


def main():
    rows = []; mae = []; tmin, tmax = 10 ** 12, 0
    for smp, evf, td in SAMPLES:
        E = pd.read_csv(evf)
        for ev in E.itertuples():
            fn = os.path.join(td, '%s_%d.npz' % (ev.sym, ev.t))
            if not os.path.exists(fn):
                continue
            z = np.load(fn); i = int(ev.t); A, B = (i - 1) * 3600, (i + 31) * 3600; n = B - A
            O, H, Lo, C = dense(z['sec'], z['p'], A, B); p0 = float(ev.p0)
            up = np.flatnonzero(H[3600:3 * 3600] >= 1.25 * p0)
            if not len(up):
                continue
            s0 = 3600 + up[0]; w1 = 8 * 3600
            df = hourly(ev.sym); h0 = int(df.index[0]); ho, hh, hl, hc = (df[k].values.astype(np.float64) for k in ('o', 'h', 'l', 'c')); fr = df.fr
            M = smap(ev.sym, i, p0); tmin, tmax = min(tmin, i), max(tmax, i)
            for lev, nm in ((1.6, 'вхід x1.6'), (2.0, 'вхід x2')):
                q = np.flatnonzero(H[s0:w1] >= lev * p0)
                if not len(q):
                    continue
                s = s0 + q[0]
                if s + 4 >= n:
                    continue
                mh = np.max(H[s0:s + 1]); fu = fuel(M, mh, 2 * mh); te = A + s + 1
                for pess in (0, 1):
                    Ep = C[s + 1] if not pess else np.min(Lo[s + 1:s + 4])
                    if pess == 0:
                        rec = dict(smp=smp, rule=nm, sym=ev.sym, t=i)
                        for hd in HOLDS:
                            e_end = min(n, s + 1 + hd * 3600); mx = np.max(H[s + 1:e_end]); mn = np.min(Lo[s + 1:e_end])
                            hend = (te + hd * 3600 - 1) // 3600
                            if s + 1 + hd * 3600 > n:
                                a = (A + n) // 3600 - h0; b = min(hend - h0, len(hh) - 1)
                                if b >= a:
                                    mx = max(mx, np.nanmax(hh[a:b + 1])); mn = min(mn, np.nanmin(hl[a:b + 1]))
                            rec['up%d' % hd] = mx / Ep - 1; rec['dn%d' % hd] = 1 - mn / Ep; rec['ret%d' % hd] = mn <= 1.3 * p0
                        mae.append(rec)
                    for stop in STOPS:
                        st = Ep * (1 + stop)
                        for tk in TPK:
                            tpl = Ep * 0.5 if tk == 'тейк 50' else (Ep * 0.7 if tk == 'тейк 30' else 1.3 * p0)
                            for hd in HOLDS:
                                b = min(n, s + 1 + hd * 3600)
                                X, kind, k = sec_exit(H, Lo, C, s + 2, b, st, tpl, pess)
                                tx = A + k
                                if kind == 2 and s + 1 + hd * 3600 > n:
                                    a = (A + n) // 3600 - h0; bh = (te + hd * 3600 - 1) // 3600 - h0
                                    bh = min(bh, len(hh) - 1)
                                    if bh >= a:
                                        X, kind, kh = hr_exit(ho, hh, hl, hc, a, bh, st, tpl)
                                        tx = (kh + h0) * 3600 + (1800 if kind != 0 else 3600)
                                    else:
                                        kind = 0
                                elif kind == 2:
                                    kind = 0
                                fs = funding(fr, te, tx); pn = max((Ep - X) / Ep - FEE + fs, -stop - FEE)
                                rows.append(dict(smp=smp, rule=nm, sym=ev.sym, t=i, pess=pess, stop=stop, tp=tk, hold=hd, pn=pn, kind=kind, fuel=fu, days=(tx - te) / 86400, fs=fs))
    R = pd.DataFrame(rows); MAE = pd.DataFrame(mae)
    mid = np.median(R.t.unique()); R['half'] = np.where(R.t < mid, 1, 2)
    # контроль: шорт будь-якої монети, що впала на 60%+ від максимуму за 60 днів, раз на добу, той самий період
    CR = []
    for d, yi in DIRS:
        for fn in sorted(glob.glob(d + '/*.npz')):
            s = os.path.basename(fn)[:-4]
            if s in SKIP or s in TRADFI:
                continue
            try:
                df = L.load(fn)
            except Exception:  # noqa: BLE001
                continue
            ix = pd.RangeIndex(int(df.index.min()), int(df.index.max()) + 1); df = df.reindex(ix); df['fr'] = df.fr.fillna(0.0)
            t = df.index.values; o, h, l, c = (df[k].values.astype(np.float64) for k in ('o', 'h', 'l', 'c'))
            peak = df.h.rolling(1440, min_periods=720).max().values; qv = df.qv.rolling(24).sum().values
            P = np.concatenate([[0.0], np.cumsum(df.fr.values)])
            m = (t % 24 == 23) & (t >= tmin) & (t <= tmax) & (c > 0) & (c <= 0.40 * peak) & (qv >= 1e6) & (np.arange(len(t)) + 170 < len(t))
            for j in np.flatnonzero(m):
                Ep = c[j]
                for stop in STOPS:
                    for tk in ('тейк 50', 'тейк 30'):
                        tpl = Ep * (0.5 if tk == 'тейк 50' else 0.7)
                        for hd in HOLDS:
                            X, kind, k = hr_exit(o, h, l, c, j + 1, j + hd, Ep * (1 + stop), tpl)
                            end = min(k + (2 if kind == 0 else 1), len(t)); fs = P[end] - P[j + 2] if end > j + 2 else 0.0
                            CR.append((t[j], stop, tk, hd, max((Ep - X) / Ep - FEE + fs, -stop - FEE)))
    CRd = pd.DataFrame(CR, columns=['t', 'stop', 'tp', 'hold', 'pn'])
    pickle.dump(dict(R=R, MAE=MAE, CR=CRd), open('/tmp/sqz3_res.pkl', 'wb'))
    # 1. наскільки далі летить сквіз
    for nm in ('вхід x1.6', 'вхід x2'):
        Z = MAE[MAE.rule == nm]
        print('\n%s: угод %d (вибірки %d / %d). Ріст ціни ПІСЛЯ входу (максимум):' % (nm, len(Z), (Z.smp == 1).sum(), (Z.smp == 2).sum()))
        for hd in HOLDS:
            u = Z['up%d' % hd]
            print('  за %d дн: медіана %+.0f%%, 75%% %+.0f%%, 90%% %+.0f%%, макс %+.0f%% | вище +50%%: %d%%, +100%%: %d%%, +150%%: %d%%, +200%%: %d%%, +300%%: %d%% | падіння від входу медіана %.0f%%, дійшло до 1.3×p0: %d%%'
                  % (hd // 24, u.median() * 100, u.quantile(.75) * 100, u.quantile(.9) * 100, u.max() * 100, (u > .5).mean() * 100, (u > 1).mean() * 100, (u > 1.5).mean() * 100,
                     (u > 2).mean() * 100, (u > 3).mean() * 100, Z['dn%d' % hd].median() * 100, Z['ret%d' % hd].mean() * 100))
    # 2. головне
    def S(Z):
        return Z.pn.mean() * 100 if len(Z) else np.nan
    P1 = R[(R.rule == 'вхід x1.6') & (R.stop == 1.5) & (R.tp == 'тейк 50') & (R.hold == 168)]; B0 = P1[P1.pess == 0]; B1 = P1[P1.pess == 1]
    C0 = CRd[(CRd.stop == 1.5) & (CRd.tp == 'тейк 50') & (CRd.hold == 168)]
    ok = (len(B0) >= 30 and all(S(B0[B0.smp == k]) > 0 for k in (1, 2)) and all(S(B0[B0.half == k]) > 0 for k in (1, 2)) and S(B1) > 0 and S(B0) > S(C0))
    print('\nГОЛОВНЕ (вхід x1.6, стоп +150%% / тейк −50%% / 7 дн): угод %d, %+.1f%% на позицію (%+.1f%% на маржу 1.5×) | вибірки %+.1f%% (%d) / %+.1f%% (%d) | половини %+.1f / %+.1f | песим. %+.1f%% | тейків %d%%, ліквідацій %d%% | контроль %+.1f%% (%d) → %s'
          % (len(B0), S(B0), S(B0) / 1.5, S(B0[B0.smp == 1]), (B0.smp == 1).sum(), S(B0[B0.smp == 2]), (B0.smp == 2).sum(), S(B0[B0.half == 1]), S(B0[B0.half == 2]), S(B1),
             (B0.kind == 1).mean() * 100, (B0.kind == -1).mean() * 100, S(C0), len(C0), 'ЗАРАХОВАНО' if ok else 'не зараховано'))
    # 3. сітка
    print('\nСітка (вхід x1.6, базове заповнення; на позицію; [на маржу]; вибірки; тейки/ліквідації; контроль):')
    for stop in STOPS:
        for tk in TPK:
            for hd in HOLDS:
                Z = R[(R.rule == 'вхід x1.6') & (R.pess == 0) & (R.stop == stop) & (R.tp == tk) & (R.hold == hd)]
                Zp = R[(R.rule == 'вхід x1.6') & (R.pess == 1) & (R.stop == stop) & (R.tp == tk) & (R.hold == hd)]
                Cc = CRd[(CRd.stop == stop) & (CRd.tp == tk) & (CRd.hold == hd)]
                print('  стоп +%3d%% %-10s %d дн: %+6.1f%% [%+6.1f%%] медіана %+6.1f%% | %+6.1f / %+6.1f | песим. %+6.1f | тейків %2d%% ліквід. %2d%% | контроль %s'
                      % (stop * 100, tk, hd // 24, S(Z), S(Z) / stop, Z.pn.median() * 100, S(Z[Z.smp == 1]), S(Z[Z.smp == 2]), S(Zp), (Z.kind == 1).mean() * 100, (Z.kind == -1).mean() * 100,
                         '%+.1f%%' % S(Cc) if len(Cc) else '—'))
    print('\nВхід x2 і фільтр «мало палива» (стоп +150%, тейк −50%, 7 дн, базове):')
    for nm in ('вхід x1.6', 'вхід x2'):
        Z = R[(R.rule == nm) & (R.pess == 0) & (R.stop == 1.5) & (R.tp == 'тейк 50') & (R.hold == 168)]
        for lab, Y in (('усі', Z), ('мало палива', Z[Z.fuel <= 0.2]), ('багато палива', Z[Z.fuel > 0.2])):
            print('  %-10s %-14s угод %2d: %+6.1f%% | вибірки %+6.1f / %+6.1f | тейків %d%%, ліквідацій %d%%' % (nm, lab, len(Y), S(Y), S(Y[Y.smp == 1]), S(Y[Y.smp == 2]), (Y.kind == 1).mean() * 100, (Y.kind == -1).mean() * 100))
    for stop, tk, hd in ((1.5, 'тейк 50', 168), (1.0, 'до 1.3×p0', 168), (3.0, 'до 1.3×p0', 168)):
        Z = R[(R.rule == 'вхід x1.6') & (R.pess == 0) & (R.stop == stop) & (R.tp == tk) & (R.hold == hd)]
        print('фандинг: стоп +%d%% %s %d дн — у середньому %+.1f%% на угоду (медіана %+.2f%%), без фандингу було б %+.1f%%; угод, де заплатили > 5%%: %d'
              % (stop * 100, tk, hd // 24, Z.fs.mean() * 100, Z.fs.median() * 100, (Z.pn - Z.fs).mean() * 100, (Z.fs < -0.05).sum()))
    Z = R[(R.rule == 'вхід x1.6') & (R.pess == 0) & (R.stop == 1.5) & (R.tp == 'тейк 50') & (R.hold == 168)].copy()
    Z = Z.merge(MAE[MAE.rule == 'вхід x1.6'][['sym', 't', 'up168']], on=['sym', 't'])
    print('\nУгоди головного варіанту (найгірші й найкращі):')
    Z['date'] = pd.to_datetime(Z.t * 3600, unit='s')
    print(Z.sort_values('pn')[['smp', 'sym', 'date', 'pn', 'kind', 'days', 'up168', 'fuel']].round(3).head(12).to_string())
    print(Z.sort_values('pn')[['smp', 'sym', 'date', 'pn', 'kind', 'days', 'up168', 'fuel']].round(3).tail(6).to_string())


if __name__ == '__main__':
    main()
