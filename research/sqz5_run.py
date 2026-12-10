"""SQZ5 (HYPOTHESES.md 10.12.2026): незалежна перевірка «швидкий сквіз → шорт» на нових подіях."""
import os, sys, pickle; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import numpy as np, pandas as pd
from sqz_run import dense, hourly
from sqz4_run import trade

EVF = os.path.join(HERE, 'replay', 'sqz5_events.csv'); TD = '/tmp/sqz5'; MD = '/tmp/sqz5/m'
FAST = 25.5


def main():
    E = pd.read_csv(EVF); rows = []
    for ev in E.itertuples():
        fn = os.path.join(TD, '%s_%d.npz' % (ev.sym, ev.t))
        if not os.path.exists(fn):
            continue
        z = np.load(fn); i = int(ev.t); A, B = (i - 1) * 3600, (i + 31) * 3600; n = B - A
        O, H, Lo, C = dense(z['sec'], z['p'], A, B); p0 = float(ev.p0)
        up = np.flatnonzero(H[3600:3 * 3600] >= 1.25 * p0)
        if not len(up):
            continue
        s0 = 3600 + up[0]
        q = np.flatnonzero(H[s0:8 * 3600] >= 1.6 * p0)
        if not len(q):
            continue
        s = s0 + q[0]
        if s + 4 >= n:
            continue
        df = hourly(ev.sym); h0 = int(df.index[0]); ho, hh, hl, hc = (df[k].values.astype(np.float64) for k in ('o', 'h', 'l', 'c')); fr = df.fr
        te = A + s + 1; oi_sq = np.nan; mf = os.path.join(MD, '%s_%d.csv' % (ev.sym, i))
        if os.path.exists(mf):
            mt = pd.read_csv(mf)
            if len(mt):
                a, b = mt[mt.ts <= i * 3600], mt[mt.ts <= te]
                if len(a) and len(b) and a.sum_open_interest.iloc[-1] > 0:
                    oi_sq = b.sum_open_interest.iloc[-1] / a.sum_open_interest.iloc[-1] - 1
        r = dict(sym=ev.sym, t=i, drop=ev.drop, dur=(s - s0) / 60, oi_sq=oi_sq, oiv=float(df.oi.get(i - 1, np.nan)) * p0, below13=C[s + 1] < 1.3 * p0)
        for pess in (0, 1):
            r['pn%d' % pess], r['kind%d' % pess] = trade(H, Lo, C, s, n, A, ho, hh, hl, hc, h0, fr, lambda e: 1.3 * p0, pess)
        r['pn50'], r['kind50'] = trade(H, Lo, C, s, n, A, ho, hh, hl, hc, h0, fr, lambda e: 0.5 * e, 0)
        rows.append(r)
    R = pd.DataFrame(rows); mid = np.median(R.t.values); R['half'] = np.where(R.t < mid, 1, 2); R['fast'] = R.dur <= FAST
    pickle.dump(R, open('/tmp/sqz5.pkl', 'wb'))

    def st(Z):
        if not len(Z):
            return '0 угод'
        return '%3d угод: %+6.1f%% (песим. %+6.1f%%, тейк −50%% %+6.1f%%) | половини %+6.1f%% (%d) / %+6.1f%% (%d) | повернулись до x1.3: %d%%, ліквідацій %d' % (
            len(Z), Z.pn0.mean() * 100, Z.pn1.mean() * 100, Z.pn50.mean() * 100, Z[Z.half == 1].pn0.mean() * 100, (Z.half == 1).sum(), Z[Z.half == 2].pn0.mean() * 100, (Z.half == 2).sum(),
            (Z.kind0 == 1).mean() * 100, (Z.kind0 == -1).sum())

    F, S = R[R.fast], R[~R.fast]
    print('Нових подій із входом на x1.6: %d (межа половин %s)' % (len(R), pd.to_datetime(mid * 3600, unit='s')))
    print('  швидкі (<= %.1f хв): %s' % (FAST, st(F)))
    print('  повільні:          %s' % st(S))
    ok = (len(F) >= 30 and all(F[F.half == h].pn0.mean() > 0 for h in (1, 2)) and all(F[F.half == h].pn0.mean() > S[S.half == h].pn0.mean() for h in (1, 2)) and F.pn1.mean() > 0)
    print('  → %s' % ('ЗАРАХОВАНО' if ok else 'не зараховано'))
    print('\nОписово:')
    for lab, Z in (('впали на 50%+, швидкі', F[F['drop'] >= 0.5]), ('впали на 50%+, повільні', S[S['drop'] >= 0.5]), ('решта монет, швидкі', F[F['drop'] < 0.5]),
                   ('решта монет, повільні', S[S['drop'] < 0.5]), ('швидкі + OI не виріс (<= +5%)', F[F.oi_sq <= 0.051]), ('швидкі + OI виріс', F[F.oi_sq > 0.051]),
                   ('швидкі + OI > $4 млн', F[F.oiv > 4.22e6]), ('швидкі, вхід ще вище x1.3', F[~F.below13])):
        print('  %-32s %s' % (lab, st(Z)))
    print('\nНайгірші швидкі угоди:')
    print(F.assign(date=pd.to_datetime(F.t * 3600, unit='s')).sort_values('pn0')[['sym', 'date', 'drop', 'dur', 'oi_sq', 'oiv', 'pn0', 'kind0']].head(12).round(3).to_string())


if __name__ == '__main__':
    main()
