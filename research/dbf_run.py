"""DBF (HYPOTHESES.md 11.12.2026): подвійне дно + OI, лонг/шорт, капіталізація як фільтри. Події — /tmp/ws3/db_ev.pkl (research/db_run.py). ST_SUP=cg3 python3 research/dbf_run.py"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
import st_lib as S

FE = [('doi_b', 'OI між доньями'), ('doi24', 'OI за 24 год'), ('oiusd', 'OI, $'), ('om', 'OI / капіталізація'), ('cap', 'капіталізація, $'), ('crowd', 'лонг/шорт рахунків'), ('dcrowd_b', 'лонг/шорт рахунків: зміна між доньями'),
      ('toppos', 'топ-трейдери (позиції)'), ('dtoppos_b', 'топ (позиції): зміна між доньями'), ('topacc', 'топ-трейдери (рахунки)'), ('dtopacc_b', 'топ (рахунки): зміна між доньями'), ('fund24', 'фандинг за 24 год, %')]


def tdiff(r, t, a, b):
    u = np.zeros(len(r)); u[a] = -(r[a] - r[a].mean()) / a.sum(); u[b] = (r[b] - r[b].mean()) / b.sum(); U = pd.Series(u).groupby(t // 168).sum().values
    return (r[b].mean() - r[a].mean()) / max(np.sqrt((U ** 2).sum()), 1e-12)


def attach(E):
    SUP = S.supply_hist(); X = {k: np.full(len(E), np.nan) for k, _ in FE}
    for s, ix in E.groupby('s').indices.items():
        df = S.load_st(s); t0 = int(df.index[0]); sup = SUP.get(s); fr24 = df.fr.fillna(0).rolling(24, min_periods=1).sum()
        for i in ix:
            t = int(E.t.values[i]); t1 = t - int(round(E.days.values[i] * 24))
            if t not in df.index or t1 not in df.index:
                continue
            a, b = df.loc[t], df.loc[t1]; g = lambda v, w: v / w - 1 if v > 0 and w > 0 else np.nan
            X['doi_b'][i] = g(a.oi, b.oi); X['doi24'][i] = g(a.oi, df.oi.get(t - 24, np.nan)); X['oiusd'][i] = a.oi * a.c if a.oi > 0 else np.nan
            X['crowd'][i] = a.crowd; X['dcrowd_b'][i] = g(a.crowd, b.crowd); X['toppos'][i] = a.toppos; X['dtoppos_b'][i] = g(a.toppos, b.toppos); X['topacc'][i] = a.topacc; X['dtopacc_b'][i] = g(a.topacc, b.topacc)
            X['fund24'][i] = fr24.get(t, np.nan) * 100
            if sup is not None and len(sup):
                d = t // 24; sv = sup.reindex([d - 1, d, d - 2, d - 3]).dropna()
                if len(sv) and sv.iloc[0] > 0:
                    X['cap'][i] = sv.iloc[0] * a.c; X['om'][i] = a.oi * a.c / X['cap'][i] if a.oi > 0 else np.nan
    return pd.DataFrame(X, index=E.index)


def table(E, F, title, crit=True):
    print('\n' + title); te = E.te.values; t = E.t.values; hits = []
    for k, nm in FE:
        x = F[k].values; r = E.x168.values; r72 = E.x72.values; ok = np.isfinite(x) & np.isfinite(r)
        if (ok & ~te).sum() < 90 or (ok & te).sum() < 90:
            print('  %-40s мало даних (%d / %d)' % (nm, (ok & ~te).sum(), (ok & te).sum())); continue
        q1, q2 = np.quantile(x[ok & ~te], [1 / 3, 2 / 3]); a = ok & (x <= q1); b = ok & (x >= q2); m = lambda mk, v=r: np.nanmean(v[mk]) * 100
        d1 = m(b & ~te) - m(a & ~te); d2 = m(b & te) - m(a & te); tt = tdiff(r, t, a, b); best = b if (m(b) > m(a)) else a
        hit = d1 * d2 > 0 and abs(tt) >= 3 and m(best & ~te) >= 1.5 and m(best & te) >= 1.5
        print('  %-40s низ (<= %.3g): %+5.1f / %+5.1f%% (n %d / %d) | верх (>= %.3g): %+5.1f / %+5.1f%% (n %d / %d) | різниця %+5.1f / %+5.1f, t %+.1f | 72 год низ %+.1f, верх %+.1f%s' % (
            nm, q1, m(a & ~te), m(a & te), (a & ~te).sum(), (a & te).sum(), q2, m(b & ~te), m(b & te), (b & ~te).sum(), (b & te).sum(), d1, d2, tt, m(a, r72), m(b, r72), '  ← ЗАРАХОВАНО' if hit and crit else ''))
        if hit:
            hits.append(nm)
    if crit:
        print('Зараховано:', hits or 'нічого')


if __name__ == '__main__':
    assert S.CG3
    E = pd.read_pickle('/tmp/ws3/db_ev.pkl').reset_index(drop=True); F = attach(E); F.to_pickle('/tmp/ws3/dbf_feat.pkl')
    print('подій %d; частка зі значенням: %s' % (len(E), {k: round(float(F[k].notna().mean()), 2) for k, _ in FE}))
    table(E, F, 'Надлишок за 7 діб: навчання / останній рік; третини за порогами навчання', True)
    m = ((E.drop48 <= -.25) & (E.reb >= .5)).values; print('\n«Як SYN» (обвал + підйом >= 50%%): %d подій — медіани ознак: %s' % (m.sum(), {k: float('%.3g' % np.nanmedian(F[k].values[m])) for k, _ in FE}))
    print('усі події — медіани: %s' % {k: float('%.3g' % np.nanmedian(F[k].values)) for k, _ in FE})
    for k, nm in FE:
        x = F[k].values; ok = m & np.isfinite(x) & np.isfinite(E.x168.values)
        if ok.sum() >= 60:
            md = np.median(x[ok]); lo = ok & (x <= md); hi = ok & (x > md); print('  як SYN, %-36s нижче медіани: 7 діб %+5.1f%% (n %d) | вище: %+5.1f%% (n %d)' % (nm, E.x168.values[lo].mean() * 100, lo.sum(), E.x168.values[hi].mean() * 100, hi.sum()))
