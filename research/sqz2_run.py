"""SQZ2 (HYPOTHESES.md 10.12.2026): «скачки + мало палива вгорі» на нових сквізах (поза вибіркою SQZ)."""
import os, sys, pickle; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import numpy as np, pandas as pd
from sqz_run import dense, whip, whip_hl, sim, smap, fuel, buyers, hourly, fr_series, FEE

TD = os.environ.get('SQZ2_DIR', '/tmp/sqz2')
EVF = os.environ.get('SQZ2_EVENTS', os.path.join(HERE, 'replay', 'sqz2_events.csv'))
FTH = 0.20; STOP, TP = 0.40, 0.50


def trade(H, Lo, C, s, n, fr, A, pess):
    tend = min(n, s + 1 + 86400)
    Ep = C[s + 1] if not pess else np.min(Lo[s + 1:s + 4])
    X, kind, k = sim(H, Lo, C, s, Ep, STOP, TP, tend, pess)
    t_in, t_out = (A + s + 1) / 3600, (A + k) / 3600
    fs = float(fr[(fr.index > t_in) & (fr.index <= t_out)].sum()) if len(fr) else 0.0
    return max((Ep - X) / Ep - FEE + fs, -0.5), int(kind)


def main():
    E = pd.read_csv(EVF); rows = []; evs = []
    for ev in E.itertuples():
        fn = os.path.join(TD, '%s_%d.npz' % (ev.sym, ev.t))
        if not os.path.exists(fn):
            print('нема секунд:', ev.sym, ev.t); continue
        z = np.load(fn); i = int(ev.t); A, B = (i - 1) * 3600, (i + 31) * 3600; n = B - A
        O, H, Lo, C = dense(z['sec'], z['p'], A, B); p0 = float(ev.p0)
        up = np.flatnonzero(H[3600:3 * 3600] >= 1.25 * p0)
        if not len(up):
            print('нема старту сквізу:', ev.sym, i); continue
        s0 = 3600 + up[0]; w1 = 8 * 3600
        M = smap(ev.sym, i, p0); hdf = hourly(ev.sym); fr = fr_series(ev.sym, i)
        evs.append(dict(sym=ev.sym, t=i, h6=hdf.h.loc[i:i + 6].max() / p0, cont3=hdf.h.loc[i:i + 24].max() / p0 >= 3,
                        fuel_16_3=fuel(M, 1.6 * p0, 3 * p0), buy_16_3=buyers(M, 1.6 * p0, 3 * p0), mx=np.max(C[s0:w1]) / p0))
        dd, ru = whip(C, s0, w1, 60); dh, rh = whip_hl(H, Lo, s0, w1, 60)
        for lev in (1.4, 1.6):
            okc = C[s0:w1] >= lev * p0; sig = {}
            q = np.flatnonzero(okc & (dd >= 0.10) & (ru >= 0.10))
            if len(q):
                sig['W10'] = s0 + q[0]
            q = np.flatnonzero(okc & (dh >= 0.10) & (rh >= 0.10))
            if len(q):
                sig['W10hl'] = s0 + q[0]
            q = np.flatnonzero(H[s0:w1] >= lev * p0)
            if len(q):
                sig['N'] = s0 + q[0]
            for nm, s in sig.items():
                if s + 4 >= n:
                    continue
                mh = np.max(H[s0:s + 1]); fu = fuel(M, mh, 2 * mh)
                pn, kind = trade(H, Lo, C, s, n, fr, A, 0); pp, _ = trade(H, Lo, C, s, n, fr, A, 1)
                rows.append(dict(rule=nm, lev=lev, sym=ev.sym, t=i, fuel_up=fu, pn=pn, pn_pess=pp, kind=kind, lvl=C[s] / p0))
    R = pd.DataFrame(rows); EV = pd.DataFrame(evs); mid = np.median(EV.t.values)
    R['half'] = np.where(R.t < mid, 1, 2); EV['half'] = np.where(EV.t < mid, 1, 2)
    R['low'] = R.fuel_up <= FTH
    pickle.dump(dict(R=R, EV=EV), open('/tmp/sqz2_res.pkl', 'wb'))
    print('Нових подій із секундами: %d; вершина за 6 год медіана x%.2f; дійшли до x1.6: %d; за добу вище x3: %d' % (len(EV), EV.mx.median(), (EV.mx >= 1.6).sum(), EV.cont3.sum()))

    def line(Z, lab):
        if not len(Z):
            return '  %-34s угод 0' % lab
        return '  %-34s угод %2d: %+6.1f%% (песим. %+6.1f%%) | половини %+6.1f%% (%d) / %+6.1f%% (%d) | вершин (тейків) %3.0f%%, стопів %3.0f%%' % (
            lab, len(Z), Z.pn.mean() * 100, Z.pn_pess.mean() * 100, Z[Z.half == 1].pn.mean() * 100, (Z.half == 1).sum(), Z[Z.half == 2].pn.mean() * 100, (Z.half == 2).sum(),
            (Z.kind == 1).mean() * 100, (Z.kind == -1).mean() * 100)

    W = R[(R.rule == 'W10') & (R.lev == 1.4)]; Wl, Wh = W[W.low], W[~W.low]
    print('\nГОЛОВНЕ (рівень x1.4, скачки за закриттями, стоп 40 / тейк 50):')
    print(line(Wl, 'скачки + мало палива (<= 0.20)')); print(line(Wh, 'контроль: скачки + багато палива'))
    if len(Wl) < 15:
        verdict = 'ДАНИХ ЗАМАЛО (< 15 угод)'
    else:
        ok = (all(Wl[Wl.half == h].pn.mean() > 0 for h in (1, 2)) and all(Wl[Wl.half == h].pn.mean() > Wh[Wh.half == h].pn.mean() for h in (1, 2)) and Wl.pn_pess.mean() > 0)
        verdict = 'ЗАРАХОВАНО' if ok else 'не зараховано'
    print('  → %s' % verdict)
    print('\nОписово:')
    for nm, lev, lab in (('W10hl', 1.4, 'x1.4 скачки за макс./мін.'), ('N', 1.4, 'x1.4 наївний шорт'), ('W10', 1.6, 'x1.6 скачки (точно як SQZ)'), ('W10hl', 1.6, 'x1.6 скачки за макс./мін.'), ('N', 1.6, 'x1.6 наївний шорт')):
        Z = R[(R.rule == nm) & (R.lev == lev)]
        print(line(Z[Z.low], lab + ', мало палива')); print(line(Z[~Z.low], lab + ', багато палива'))
    print('\nP1/P2 на нових подіях (Спірмен з висотою за 6 год; усього / половини):')
    for col in ('fuel_16_3', 'buy_16_3'):
        r = [EV[[col, 'h6']].dropna().corr('spearman').iloc[0, 1]] + [EV[EV.half == h][[col, 'h6']].dropna().corr('spearman').iloc[0, 1] for h in (1, 2)]
        print('  %-10s ρ %+.2f (%+.2f / %+.2f)' % (col, *r))
    old = pickle.load(open('/tmp/sqz_res.pkl', 'rb'))['R']
    o = old[(old.rule == 'W10') & (old.pess == 0) & (old.stop == 0.4) & (old.tp == 0.5)]
    print('\nРазом із першою вибіркою (описово; перша вибірка — та, де зачіпку знайдено), скачки за закриттями:')
    for lab, Zo, Zn in (('мало палива', o[o.fuel_up <= FTH], Wl), ('багато палива', o[o.fuel_up > FTH], Wh)):
        v = np.r_[Zo.pn.values, Zn.pn.values]; k = np.r_[Zo.kind.values, Zn.kind.values]
        print('  %-14s угод %d: %+.1f%% | вершин %.0f%%, стопів %.0f%%' % (lab, len(v), v.mean() * 100 if len(v) else np.nan, (k == 1).mean() * 100 if len(k) else np.nan, (k == -1).mean() * 100 if len(k) else np.nan))
    print('\nУгоди головного правила і контролю:')
    print(W[['sym', 't', 'lvl', 'fuel_up', 'pn', 'pn_pess', 'kind', 'half']].assign(date=pd.to_datetime(W.t * 3600, unit='s')).sort_values('fuel_up').round(3).to_string())


if __name__ == '__main__':
    main()
