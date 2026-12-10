"""SQZ6 (HYPOTHESES.md 10.12.2026): менші сплески і «коридор» параметрів шорту швидкого сплеску."""
import os, sys, pickle, itertools; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import numpy as np, pandas as pd
from sqz_run import dense, hourly
from sqz4_run import trade

EVF = os.path.join(HERE, 'replay', 'sqz6_events.csv'); DIRS6 = ['/tmp/sqz6-%d' % k for k in range(4)]
SS = (0.10, 0.15, 0.20); LS = (0.30, 0.40, 0.50); FS = (15, 25, 40); OS = (0.05, 0.10, None); TS = (1 / 3, 1 / 2, 2 / 3)
MAIN = (0.15, 0.40, 25, 0.05, 1 / 2)


def find(name):
    for d in DIRS6:
        if os.path.exists(os.path.join(d, name)):
            return os.path.join(d, name), d
    return None, None


def main():
    E = pd.read_csv(EVF); rows = []
    for ev in E.itertuples():
        fn, d = find('%s_%d.npz' % (ev.sym, ev.t))
        if not fn:
            continue
        z = np.load(fn); i = int(ev.t); A, B = (i - 1) * 3600, (i + 31) * 3600; n = B - A
        O, H, Lo, C = dense(z['sec'], z['p'].astype(np.float64), A, B); p0 = float(ev.p0)
        df = hourly(ev.sym)
        if not len(df):
            continue
        h0 = int(df.index[0]); ho, hh, hl, hc = (df[k].values.astype(np.float64) for k in ('o', 'h', 'l', 'c')); fr = df.fr
        mt = None; mf = os.path.join(d, 'm', '%s_%d.csv' % (ev.sym, i))
        if os.path.exists(mf):
            mt = pd.read_csv(mf)
            if not len(mt):
                mt = None
        for S in SS:
            up = np.flatnonzero(H[3600:3 * 3600] >= (1 + S) * p0)
            if not len(up):
                continue
            s0 = 3600 + up[0]
            for L in LS:
                if L <= S:
                    continue
                q = np.flatnonzero(H[s0:8 * 3600] >= (1 + L) * p0)
                if not len(q):
                    continue
                s = s0 + q[0]
                if s + 4 >= n:
                    continue
                te = A + s + 1; oi = np.nan
                if mt is not None:
                    a, b = mt[mt.ts <= i * 3600], mt[mt.ts <= te]
                    if len(a) and len(b) and a.sum_open_interest.iloc[-1] > 0:
                        oi = b.sum_open_interest.iloc[-1] / a.sum_open_interest.iloc[-1] - 1
                mx = np.max(H[s0:8 * 3600]) / p0
                for T in TS:
                    tp = p0 * (1 + T * L)
                    r = dict(sym=ev.sym, t=i, S=S, L=L, T=round(T, 3), dur=(s - s0) / 60, oi=oi, mx=mx)
                    for pess in (0, 1):
                        r['pn%d' % pess], r['kind%d' % pess] = trade(H, Lo, C, s, n, A, ho, hh, hl, hc, h0, fr, lambda e, tp=tp: tp, pess)
                    rows.append(r)
    R = pd.DataFrame(rows); mid = np.median(E.t.values); R['tr'] = R.t < mid
    pickle.dump(R, open('/tmp/sqz6.pkl', 'wb'))
    months_te = (R[~R.tr].t.max() - mid) / 24 / 30.4; months_tr = (mid - R[R.tr].t.min()) / 24 / 30.4

    def sel(S, L, F, Oth, T):
        Z = R[(R.S == S) & (R.L == L) & (np.isclose(R['T'], round(T, 3))) & (R.dur <= F)]
        return Z if Oth is None else Z[Z.oi <= Oth]

    def st(Z):
        if not len(Z):
            return '0 угод'
        return '%3d угод: %+6.1f%% (песим. %+6.1f%%) | тейків %2d%%, ліквідацій %d (%.1f%%)' % (
            len(Z), Z.pn0.mean() * 100, Z.pn1.mean() * 100, (Z.kind0 == 1).mean() * 100, (Z.kind0 == -1).sum(), (Z.kind0 == -1).mean() * 100)

    print('Подій із секундами: %d; межа навчання/перевірки %s (навчання ~%.0f міс., перевірка ~%.1f міс.)' % (R.t.nunique(), pd.to_datetime(mid * 3600, unit='s'), months_tr, months_te))
    Z = sel(*MAIN); h1, h2 = Z[Z.tr], Z[~Z.tr]
    ok = len(Z) >= 60 and h1.pn0.mean() > 0 and h2.pn0.mean() > 0 and Z.pn1.mean() > 0 and (Z.kind0 == -1).mean() <= 0.05
    print('\nГОЛОВНЕ SQZ6 (старт +15%%, вхід +40%%, <= 25 хв, OI <= +5%%, тейк на 1.2 × p0, стоп +150%%, 7 дн):\n  усього %s\n  навчання %s\n  перевірка %s\n  → %s'
          % (st(Z), st(h1), st(h2), 'ЗАРАХОВАНО' if ok else 'не зараховано'))
    print('  на місяць: %.1f угоди (перевірка)' % (len(h2) / months_te))
    print('  описово: швидкі без фільтра OI: %s' % st(sel(0.15, 0.40, 25, None, 0.5)))
    print('           повільні (> 25 хв), OI <= 5%%: %s' % st(R[(R.S == 0.15) & (R.L == 0.40) & np.isclose(R['T'], 0.5) & (R.dur > 25) & (R.oi <= 0.05)]))
    print('           понад чинне SQ (сплеск не дійшов до +60%%): %s' % st(Z[Z.mx < 1.6]))
    print('           дійшов до +60%%: %s' % st(Z[Z.mx >= 1.6]))
    # сітка
    G = []
    for S, L, F, Oth, T in itertools.product(SS, LS, FS, OS, TS):
        if L <= S:
            continue
        Z = sel(S, L, F, Oth, T); a, b = Z[Z.tr], Z[~Z.tr]
        G.append(dict(S=S, L=L, F=F, O=Oth if Oth is not None else -1, T=round(T, 3), ntr=len(a), mtr=a.pn0.mean() * 100 if len(a) else np.nan, liqtr=(a.kind0 == -1).mean() if len(a) else np.nan,
                      nte=len(b), mte=b.pn0.mean() * 100 if len(b) else np.nan, pte=b.pn1.mean() * 100 if len(b) else np.nan, liqte=(b.kind0 == -1).mean() if len(b) else np.nan,
                      ste=b.pn0.sum() * 100 if len(b) else 0))
    G = pd.DataFrame(G); pickle.dump(dict(R=R, G=G), open('/tmp/sqz6.pkl', 'wb'))
    cand = G[(G.ntr >= 40) & (G.liqtr <= 0.05)].sort_values('mtr', ascending=False).head(5)
    lab = lambda r: 'старт +%d%%, вхід +%d%%, <= %d хв, OI %s, тейк %s руху' % (r.S * 100, r.L * 100, r.F, 'без фільтра' if r.O < 0 else '<= +%d%%' % (r.O * 100), {0.333: '1/3', 0.5: '1/2', 0.667: '2/3'}[r.T])
    print('\nСІТКА: %d варіантів; 5 найкращих на навчанні (>= 40 угод, ліквідацій <= 5%%) → перевірка:' % len(G))
    for r in cand.itertuples():
        ok = r.nte >= 30 and r.mte > 0 and r.pte > 0 and r.liqte <= 0.05
        print('  %s\n     навчання %d угод %+.1f%% (ліквід. %.1f%%) → ПЕРЕВІРКА %d угод %+.1f%% (песим. %+.1f%%, ліквід. %.1f%%, %.1f угоди на місяць) → %s'
              % (lab(r), r.ntr, r.mtr, r.liqtr * 100, r.nte, r.mte, r.pte, r.liqte * 100, r.nte / months_te, 'ЗАРАХОВАНО' if ok else 'не зараховано'))
    print('\nКОРИДОР навколо головного правила (навчання → перевірка, на угоду):')
    base = dict(S=0.15, L=0.40, F=25, O=0.05, T=0.5)
    for k, vals in (('S', SS), ('L', LS), ('F', FS), ('O', (0.05, 0.10, -1)), ('T', (0.333, 0.5, 0.667))):
        out = []
        for v in vals:
            q = dict(base, **{k: v}); q['T'] = round(q['T'], 3)
            g = G[(G.S == q['S']) & (G.L == q['L']) & (G.F == q['F']) & (G.O == q['O']) & (np.isclose(G['T'], q['T']))]
            if len(g):
                g = g.iloc[0]; out.append('%s=%s: %d %+.1f%% → %d %+.1f%%' % (k, v, g.ntr, g.mtr, g.nte, g.mte))
        print('  ' + ' | '.join(out))
    print('\nСкільки варіантів сітки в плюсі на перевірці (>= 30 угод): %d з %d; на навчанні: %d з %d'
          % (((G.nte >= 30) & (G.mte > 0)).sum(), (G.nte >= 30).sum(), ((G.ntr >= 30) & (G.mtr > 0)).sum(), (G.ntr >= 30).sum()))
    best = G[(G.nte >= 30)].sort_values('ste', ascending=False).head(5)
    print('Описово (підглядання): найбільший сумарний заробіток на перевірці:')
    for r in best.itertuples():
        print('  %s: %d угод %+.1f%% (сума %+.0f%%), навчання %d угод %+.1f%%' % (lab(r), r.nte, r.mte, r.ste, r.ntr, r.mtr))


if __name__ == '__main__':
    main()
