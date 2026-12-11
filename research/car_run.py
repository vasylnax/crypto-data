"""CAR (HYPOTHESES.md 11.12.2026): спот лонг + ф'ючерс шорт, збір фандингу. ST_SUP=cg3 python3 research/car_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S

XS = (.002, .005, .010); HOLDS = (168, 336, 720); COST = 0.005; CAP = 1.5


def tclu(v, t):
    q = pd.DataFrame({'v': v - v.mean(), 'g': t // 168}).groupby('g').v.sum().values
    return v.mean() / max(np.sqrt((q ** 2).sum()) / len(v), 1e-12)


def main():
    rows = []; ncoin = 0
    for s in S.all_names():
        df = S.load_st(s); df = df.loc[:df.c.last_valid_index()]; c = df.c.values.astype(float); sc = df.sc.values.astype(float); n = len(c); g = df.index.values
        if n < 400 or not np.isfinite(sc).any():
            continue
        ncoin += 1; fr = np.nan_to_num(df.fr.values.astype(float)); P = np.r_[0, np.cumsum(fr)]            # P[k] = сума ставок до години k (не включно)
        qv = pd.Series(df.qv.values).rolling(24).sum().values; sq = pd.Series(df.sqv.values).rolling(24).sum().values
        for X in XS:
            for H in HOLDS:
                nxt = 0
                for i in range(168, n - H - 1):
                    if g[i] % 24 or i < nxt:
                        continue
                    f7 = P[i + 1] - P[i - 167]
                    if not (f7 >= X and c[i] > 0 and sc[i] > 0 and qv[i] >= 3e6 and sq[i] >= 1e6 and c[i + H] > 0 and sc[i + H] > 0):
                        continue
                    fund = P[i + H + 1] - P[i + 1]; basis = (c[i + H] / c[i] - 1) - (sc[i + H] / sc[i] - 1); mx = np.nanmax(df.h.values[i + 1:i + H + 1]) / c[i] - 1
                    rows.append((X, H, s, int(g[i]), f7, fund, basis, fund - basis - COST, c[i] / sc[i] - 1, mx)); nxt = i + H
    E = pd.DataFrame(rows, columns=['X', 'H', 's', 't', 'f7', 'fund', 'basis', 'r', 'prem', 'mx']); E['te'] = E.t >= S.T_L; print('монет зі спотом: %d' % ncoin); hits = []
    for X in XS:
        okh = []; print('\nФандинг за 7 діб перед входом >= %.1f%%' % (X * 100))
        for H in HOLDS:
            g = E[(E.X == X) & (E.H == H)]; a = g[~g.te]; b = g[g.te]
            if min(len(a), len(b)) < 100:
                print('   %2d діб: мало угод (%d / %d)' % (H // 24, len(a), len(b))); okh.append(False); continue
            t = tclu(g.r.values, g.t.values); apr = lambda q: q.r.mean() / (H / 24) * 365 / CAP * 100; ok = bool(a.r.mean() > 0 and b.r.mean() > 0 and t >= 3 and apr(a) >= 15 and apr(b) >= 15); okh.append(ok)
            print('   %2d діб: угод %4d / %4d (монет %d / %d) | фандинг %+5.2f / %+5.2f%% | зміна базису %+5.2f / %+5.2f%% | разом після витрат %+5.2f / %+5.2f%% (t %+.1f) | плюсових %2.0f / %2.0f%% | річних на капітал %+4.0f / %+4.0f%% | монета росла > +80%% у %.0f%% угод%s' % (
                H // 24, len(a), len(b), a.s.nunique(), b.s.nunique(), a.fund.mean() * 100, b.fund.mean() * 100, a.basis.mean() * 100, b.basis.mean() * 100, a.r.mean() * 100, b.r.mean() * 100, t, (a.r > 0).mean() * 100, (b.r > 0).mean() * 100, apr(a), apr(b), (g.mx > .8).mean() * 100, '  ← умова виконана' if ok else ''))
        if any(okh[i] and okh[i + 1] for i in range(len(okh) - 1)):
            hits.append(X)
    print('\nЗараховано:', hits or 'нічого')
    g = E[(E.X == .005) & (E.H == 336)]; y = pd.to_datetime(g.t * 3600, unit='s').dt.to_period('Q'); print('X 0.5%, 14 діб — по кварталах (угод, разом після витрат %):', {str(k): (len(v), round(v.r.mean() * 100, 2)) for k, v in g.groupby(y)})
    E.to_pickle('/tmp/ws3/car_ev.pkl')


if __name__ == '__main__':
    assert S.CG3; main()
