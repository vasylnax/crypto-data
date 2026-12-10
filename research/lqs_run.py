"""LQS (HYPOTHESES.md 10.12.2026): теплова карта ліквідацій для шорту — SA з фільтром, ринок загалом, діючий шорт v2."""
import glob, os, sys, time, pickle; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import numpy as np, pandas as pd
import bth_lib as L
from search_run import DIRS, T_Y2, T_L, SKIP, COST, SLIP
from tt_run import TRADFI
from oml_run import tweek
from sx2_run import outs, pick

_src = open(os.path.join(HERE, 'liq_run.py')).read(); exec(_src[_src.index('W=168'):_src.index('def first')])  # liq(): як у L1 і боті

FS = (0.8, 0.7, 0.6, 0.5)
ST = np.array([0.30]); TPS = np.array([0.30, 0.50]); HD = np.array([720])
TH = 0.39
YN = ('2023-24', '2024-25', 'ост. рік')


def yof(t):
    return np.where(t < T_Y2, 0, np.where(t < T_L, 1, 2))


def main():
    t0 = time.time(); C = []; EV = []; MK = []; o2 = np.empty(2)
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
            if df.c.notna().sum() < 24 * 30:
                continue
            lo, hi = {0: (0, T_Y2), 1: (T_Y2, T_L), 2: (T_L, 10 ** 9)}[yi]
            t = df.index.values; c = df.c; oi = df.oi; qv = df.qv.rolling(24).sum().values
            ok = (t >= lo) & (t < hi) & (qv >= 3e6) & np.isfinite(c.values) & (t <= t.max() - 722)
            lo90 = (c / df.l.rolling(2160, min_periods=1500).min()).values
            hi7 = (c / df.h.rolling(168, min_periods=120).max() - 1).values
            oir = (oi / oi.rolling(168, min_periods=117).max()).values
            up, dn = liq(df); r = up / (dn + 1e-9)
            h, l, cv, fr = (df[k].values.astype(np.float64) for k in ('h', 'l', 'c', 'fr'))
            P = np.concatenate([[0.0], np.cumsum(fr)])
            ci = len(C); C.append((s, yi, int(t[0]), h, l, cv, P, ok, r))
            bm = ok & (lo90 >= 2) & (hi7 <= -0.10) & (hi7 >= -0.35)
            for f in FS:
                for i in pick(bm & (np.nan_to_num(oir, nan=9) <= f), 168):
                    outs(h, l, cv, P, i, ST, TPS, HD, COST, SLIP, o2)
                    EV.append((f, ci, yi, int(t[i]), r[i], o2[0], o2[1]))
            for i in np.flatnonzero(ok & (t % 24 == 0) & np.isfinite(r)):
                outs(h, l, cv, P, i, ST, TPS, HD, COST, SLIP, o2)
                MK.append((yi, int(t[i]), r[i], o2[0]))
    print('монет-років %d, подій SA %d, ринкових точок %d, %.0f с' % (len(C), len(EV), len(MK), time.time() - t0), flush=True)
    E = pd.DataFrame(EV, columns=['f', 'ci', 'yi', 't', 'r', 'v30', 'v50'])
    byyear = {}
    for ci, x in enumerate(C):
        byyear.setdefault(x[1], []).append(ci)
    bc = {}; one = np.empty(2)

    def base(yi, ta):
        if (yi, ta) in bc:
            return bc[(yi, ta)]
        vs = []
        for ci in byyear[yi]:
            s, _, ts, h, l, cv, P, ok, r = C[ci]; i = ta - ts
            if 0 <= i < len(cv) and ok[i]:
                outs(h, l, cv, P, i, ST, TPS, HD, COST, SLIP, one)
                if one[0] == one[0]:
                    vs.append(one.copy())
        bc[(yi, ta)] = np.nanmean(np.array(vs), axis=0) if vs else np.array([np.nan, np.nan])
        return bc[(yi, ta)]

    B = np.array([base(y, ta) for y, ta in zip(E.yi.values, E.t.values)]); E['b30'] = B[:, 0]; E['b50'] = B[:, 1]
    E['x30'] = E.v30 - E.b30; E['x50'] = E.v50 - E.b50
    print('база готова, %.0f с' % (time.time() - t0), flush=True)

    def row(Z, col='v30', xc='x30'):
        out = []
        for y in (0, 1, 2):
            z = Z[(Z.yi == y) & Z[col].notna()]
            out.append((len(z), z[col].mean() * 100 if len(z) else np.nan, z[xc].mean() * 100 if len(z) else np.nan))
        return out

    def fmt(rw):
        return ' | '.join('%s: %d угод %+.2f%% (надл. %+.2f)' % (YN[k], n, m, x) for k, (n, m, x) in enumerate(rw))

    print('\nLQS1: шорт SA (памп >=2x, відкат 10–35%%, OI за 7 днів), стоп 30 / тейк 30 / 30 дн; фільтр r <= %.2f (під ціною більше ліквідацій лонгів)' % TH)
    res = []
    for f in FS:
        Z = E[E.f == f]; F_ = Z[Z.r <= TH]
        a = row(Z); b = row(F_); sh = (Z.r <= TH).mean() * 100
        te = F_[(F_.yi == 2) & F_.v30.notna()]; v = te.v30.values; tt = te.t.values
        if len(v) >= 3:
            mid = np.median(tt); h1, h2 = v[tt < mid].mean() * 100, v[tt >= mid].mean() * 100; tw = tweek(v, tt); xm = te.x30.mean() * 100
        else:
            h1 = h2 = tw = xm = np.nan
        okt = b[0][1] > 0 and b[1][1] > 0 and b[0][1] > a[0][1] and b[1][1] > a[1][1]
        okv = len(v) >= 30 and v.mean() * 100 >= 2 and tw >= 2 and h1 > 0 and h2 > 0 and xm > 0 and xm > a[2][2]
        print('  OI <=%d%%  без фільтра: %s\n            r <= %.2f (%.0f%% подій): %s\n            ост. рік: t %.1f, половини %+.2f / %+.2f → %s'
              % (f * 100, fmt(a), TH, sh, fmt(b), tw, h1, h2, 'ЗАРАХОВАНО' if (okt and okv) else ('не пройшов навчання' if not okt else 'не зараховано')), flush=True)
        b50 = row(F_, 'v50', 'x50'); a50 = row(Z, 'v50', 'x50')
        print('            [тейк 50] без фільтра: %s\n                      з фільтром:  %s' % (fmt(a50), fmt(b50)))
        res.append((f, a, b, okt, okv))
    print('\nОписово: SA за третинами r (межі з навчання), стоп 30 / тейк 30 / 30 дн:')
    for f in FS:
        Z = E[E.f == f]; q1, q2 = np.nanquantile(Z[Z.yi < 2].r, [1 / 3, 2 / 3])
        print('  OI <=%d%% (межі r %.2f / %.2f):' % (f * 100, q1, q2))
        for lab, m in (('нижня (лонги під ціною)', Z.r <= q1), ('середня', (Z.r > q1) & (Z.r <= q2)), ('верхня (шорти над ціною)', Z.r > q2)):
            print('     %-26s %s' % (lab, fmt(row(Z[m]))))
    # LQS2: ринок загалом
    M = pd.DataFrame(MK, columns=['yi', 't', 'r', 'v']).dropna(subset=['v'])
    M['x'] = M.v - M.groupby('t').v.transform('mean')
    q1, q2 = np.nanquantile(M[M.yi < 2].r, [1 / 3, 2 / 3])
    print('\nLQS2: шорт будь-якої монети раз на добу (стоп 30 / тейк 30 / 30 дн), надлишок над середнім того ж дня; межі r %.2f / %.2f' % (q1, q2))
    for lab, m in (('нижня (лонги під ціною)', M.r <= q1), ('середня', (M.r > q1) & (M.r <= q2)), ('верхня (шорти над ціною)', M.r > q2)):
        Z = M[m]
        print('  %-26s %s' % (lab, ' | '.join('%s: %d, %+.2f%% (надл. %+.2f)' % (YN[y], (Z.yi == y).sum(), Z[Z.yi == y].v.mean() * 100, Z[Z.yi == y].x.mean() * 100) for y in (0, 1, 2))))
    # LQS3: діючий шорт v2
    V2 = pd.read_csv(os.path.join(HERE, 'replay', 'v2_trades.csv')); V2 = V2[V2.kind != 'nofill'].copy()
    idx = {}
    for ci, x in enumerate(C):
        idx.setdefault(x[0], []).append(ci)
    rr = []
    for s, t in zip(V2.sym.values, V2.t.values):
        val = np.nan
        for ci in idx.get(s, []):
            i = int(t) - C[ci][2]
            if 0 <= i < len(C[ci][8]):
                val = C[ci][8][i]
                if val == val:
                    break
        rr.append(val)
    V2['r'] = rr; V2['yi'] = yof(V2.t.values); V2 = V2.dropna(subset=['r', 'res_bn'])
    q1, q2 = np.nanquantile(V2[V2.yi < 2].r, [1 / 3, 2 / 3])
    print('\nLQS3: діючий шорт v2 (%d угод з картою), результат на Binance за третинами r (межі %.2f / %.2f):' % (len(V2), q1, q2))
    for lab, m in (('нижня (лонги під ціною)', V2.r <= q1), ('середня', (V2.r > q1) & (V2.r <= q2)), ('верхня (шорти над ціною)', V2.r > q2)):
        Z = V2[m]
        print('  %-26s %s' % (lab, ' | '.join('%s: %d угод %+.2f%%' % (YN[y], (Z.yi == y).sum(), Z[Z.yi == y].res_bn.mean() * 100) for y in (0, 1, 2))))
    pickle.dump(dict(E=E, M=M, V2=V2, res=res), open('/tmp/lqs.pkl', 'wb'))
    print('готово %.0f с' % (time.time() - t0))


if __name__ == '__main__':
    main()
