"""L1HI (HYPOTHESES.md 20.12.2026): чи видно на вході L1, яка угода піде на тейк — глибина від максимуму 180 діб (d180) і розтягнутість від дна 90 діб (lo90r).
ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/l1hi_run.py"""
import os, sys, pickle, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, lstop6_run as L6

STOP = 0.34


def tw(v, w):
    v = np.asarray(v, float); q = pd.DataFrame({'v': v - v.mean(), 'w': np.asarray(w)}).groupby('w').v.sum().values
    return v.mean() / max(np.sqrt((q ** 2).sum()) / len(v), 1e-12)


def main():
    R = pickle.load(open('/tmp/ws3/lstop6_rec.pkl', 'rb')); z = np.load('/tmp/tier/mats.npz'); C = z['C']; lo = int(z['lo']); names = S.all_names(); rows = []; bad = 0
    for r in R:
        k, t, e = r['ci'], r['t'], r['e']; i = t - lo; c = C[k, max(0, i - 4320):i + 1]; ok = np.isfinite(c) & (c > 0)
        if i < 0 or not np.isfinite(C[k, i]) or abs(C[k, i] / e - 1) > 0.05: bad += 1
        pnl, tx, why = L6.sim(r, STOP)
        d180 = e / c[ok].max() - 1 if ok.sum() >= 2160 else np.nan; c90 = C[k, max(0, i - 2160):i + 1]; o9 = np.isfinite(c90) & (c90 > 0)
        c365 = C[k, max(0, i - 8760):i + 1]; o3 = np.isfinite(c365) & (c365 > 0)
        rows.append(dict(s=names[k], t=t, r=pnl / L6.USD, why=why, d180=d180, d365=e / c365[o3].max() - 1 if o3.sum() >= 2160 else np.nan, lo90r=e / c90[o9].min() - 1 if o9.sum() >= 240 else np.nan, hist=int(ok.sum())))
    D = pd.DataFrame(rows); D['wk'] = D.t // 168; D['tr'] = D.t < S.T_L
    print('сигналів %d (ціна входу не збіглась із матрицею: %d); вихід: стоп %.0f%% / тейк 100%% / 30 діб; усі: %+.2f%% на угоду, стопів %.0f%%, тейків %.0f%%; навчання %d, останній рік %d' % (len(D), bad, 100 * STOP, 100 * D.r.mean(), 100 * (D.why == 'стоп').mean(), 100 * (D.why == 'тейк').mean(), D.tr.sum(), (~D.tr).sum()))
    print('історії < 90 діб (d180 невідома): %d сигналів: %+.2f%% на угоду, стопів %.0f%%' % (D.d180.isna().sum(), 100 * D[D.d180.isna()].r.mean(), 100 * (D[D.d180.isna()].why == 'стоп').mean()))
    for f, nm in (('d180', 'А: від максимуму 180 діб'), ('lo90r', 'Б: від дна 90 діб'), ('d365', '(довідково) від максимуму року')):
        Q = D.dropna(subset=[f]).copy(); Q['g'] = pd.qcut(Q[f].rank(method='first'), 3, labels=False); print('\n== %s (сигналів %d) ==' % (nm, len(Q)))
        for g in (0, 1, 2):
            q = Q[Q.g == g]; a, b = q[q.tr], q[~q.tr]
            print('  третина %d [%+.0f%% … %+.0f%%]: %3d угод, %+6.2f%% на угоду, стопів %2.0f%%, тейків %2.0f%% | навчання %+6.2f%% (n %3d, стопів %2.0f%%, тейків %2.0f%%) | останній рік %+6.2f%% (n %3d, стопів %2.0f%%, тейків %2.0f%%)' % (
                g + 1, 100 * q[f].min(), 100 * q[f].max(), len(q), 100 * q.r.mean(), 100 * (q.why == 'стоп').mean(), 100 * (q.why == 'тейк').mean(), 100 * a.r.mean(), len(a), 100 * (a.why == 'стоп').mean(), 100 * (a.why == 'тейк').mean(), 100 * b.r.mean(), len(b), 100 * (b.why == 'стоп').mean(), 100 * (b.why == 'тейк').mean()))
        x, y = Q[Q.g == 0], Q[Q.g == 2]; v = pd.concat([x.assign(z=1), y.assign(z=0)])
        # різниця «третина 1 мінус третина 3»: t за тижнями через регресію на індикатор
        dz = v.z - v.z.mean(); num = (dz * (v.r - v.r.mean())); beta = num.sum() / (dz ** 2).sum(); res = (v.r - v.r.mean()) - beta * dz; sc = pd.DataFrame({'u': dz * res, 'w': v.wk}).groupby('w').u.sum().values; se = np.sqrt((sc ** 2).sum()) / (dz ** 2).sum()
        print('  третина 1 мінус третина 3: увесь період %+.2f в.п. (t за тижнями %+.1f); навчання %+.2f; останній рік %+.2f; стопів: навчання %+.0f в.п., останній рік %+.0f в.п.' % (
            100 * (x.r.mean() - y.r.mean()), beta / se, 100 * (x[x.tr].r.mean() - y[y.tr].r.mean()), 100 * (x[~x.tr].r.mean() - y[~y.tr].r.mean()),
            100 * ((x[x.tr].why == 'стоп').mean() - (y[y.tr].why == 'стоп').mean()), 100 * ((x[~x.tr].why == 'стоп').mean() - (y[~y.tr].why == 'стоп').mean())))
    D.to_pickle('/tmp/ws3/l1hi.pkl')


if __name__ == '__main__':
    main()
