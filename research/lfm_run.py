"""LFM (HYPOTHESES.md 11.12.2026): ведення угоди LF за даними в процесі. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/lfm_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
from numba import njit
import st_lib as S, ws2_search as W, dx_run as DX

FE = [('doi', 'OI в монетах від входу'), ('dcrowd', 'лонг/шорт рахунків від входу'), ('dtop', 'топ-трейдери (позиції) від входу'), ('fund7', 'фандинг за 7 діб, %'), ('lr', 'теплова карта (шорт-лікв. зверху / лонг-лікв. знизу)'),
      ('oiusd', 'OI, $'), ('days', 'діб до точки')]


@njit(cache=True)
def marks(c, i, jx, up, dn):
    """Перша година до виходу, коли результат за закриттям >= up; перша, коли <= -dn."""
    e = c[i]; ja = -1; jb = -1
    for j in range(i + 1, jx):
        if c[j] > 0:
            r = c[j] / e - 1
            if ja < 0 and r >= up:
                ja = j
            if jb < 0 and r <= -dn:
                jb = j
    return ja, jb


@njit(cache=True)
def alt(h, l, c, P, i, j, mode, par, COST, SLIP):
    """Продовження від точки j до 30 діб від входу. mode 1: трейлінг par від максимуму, без тейка; mode 2: тейк +200%, стоп у беззбиток."""
    e = c[i]; N = len(c); end = min(i + 720, N - 1); P0 = P[i + 1]; peak = 0.0
    for q in range(i + 1, j + 1):
        if h[q] > peak:
            peak = h[q]
    for q in range(j + 1, end + 1):
        if not (l[q] > 0):
            continue
        if mode == 1:
            lvl = peak * (1 - par)
            if l[q] <= lvl:
                return lvl / e - 1 - SLIP - COST - (P[q] - P0)
            if h[q] > peak:
                peak = h[q]
        else:
            if l[q] <= e:
                return -SLIP - COST - (P[q] - P0)
            if h[q] >= e * 3:
                return 2.0 - COST - (P[q] - P0)
    q = end
    while q > j and not (c[q] > 0):
        q -= 1
    return c[q] / e - 1 - COST - (P[min(q + 1, N - 1)] - P0)


def tdiffw(d, t):
    g = pd.DataFrame({'v': d - d.mean(), 'w': t // 168}).groupby('w').v.sum().values
    return d.mean() / max(np.sqrt((g ** 2).sum()) / len(d), 1e-12)


def tdiff2(r, t, a, b):
    u = np.zeros(len(r)); u[a] = -(r[a] - r[a].mean()) / a.sum(); u[b] = (r[b] - r[b].mean()) / b.sum(); U = pd.Series(u).groupby(t // 168).sum().values
    return (r[b].mean() - r[a].mean()) / max(np.sqrt((U ** 2).sum()), 1e-12)


def build():
    X, O, ci, t, yr, tr, te, tix, base = W.prep(); full = tr | te; le = lambda f, th: np.nan_to_num(X[f], nan=np.inf) <= th; ge = lambda f, th: np.nan_to_num(X[f], nan=-np.inf) >= th
    idx = S.dedup_rows(ci, t, np.flatnonzero(full & le('loi', 6.5383) & le('lcap', 8.01) & ge('fsum168', 0.287)), 168); names = S.all_names(); tl = X['tail'][idx] > 0; rows = []
    for c_ in np.unique(ci[idx]):
        df = S.load_st(names[int(c_)]); df = df.loc[:df.c.last_valid_index()]; t0 = int(df.index[0]); h, l, c = (df[q].values.astype(np.float64) for q in ('h', 'l', 'c')); P = np.cumsum(np.nan_to_num(df.fr.values.astype(np.float64))); N = len(c)
        oi = np.where(df.oi.values > 0, df.oi.values, np.nan); up, dn = S.liq(df); lr = up / np.where(dn > 0, dn, np.nan); f7 = df.fr.fillna(0).rolling(168, min_periods=24).sum().values * 100; cr = df.crowd.values; tp = df.toppos.values
        for k in np.flatnonzero(ci[idx] == c_):
            i = int(t[idx[k]]) - t0; r, jx = DX.dyn(h, l, c, P, i, 1, 0.5, 1.0, 720, 0, 0, 0, S.COST, S.SLIP, bool(tl[k]))
            if jx < 0 or not np.isfinite(r):
                continue
            ja, jb = marks(c, i, jx, 0.30, 0.20); jc = i + 168 if jx > i + 168 and c[i + 168] > 0 else -1
            for pt, j in (('П', ja), ('М', jb), ('Ч', jc)):
                if j < 0:
                    continue
                vc = c[j] / c[i] - 1 - S.COST - (P[min(j + 1, N - 1)] - P[i + 1])
                rows.append((pt, names[int(c_)], t0 + i, r, vc, alt(h, l, c, P, i, j, 1, 0.25, S.COST, S.SLIP), alt(h, l, c, P, i, j, 1, 0.40, S.COST, S.SLIP), alt(h, l, c, P, i, j, 2, 0, S.COST, S.SLIP),
                             oi[j] / oi[i] - 1, cr[j] / cr[i] - 1 if cr[i] > 0 else np.nan, tp[j] / tp[i] - 1 if tp[i] > 0 else np.nan, f7[j], lr[j], oi[j] * c[j], (j - i) / 24))
            rows.append(('усі', names[int(c_)], t0 + i, r) + (np.nan,) * 11)
    E = pd.DataFrame(rows, columns=['pt', 's', 't', 'hold', 'close', 'tr25', 'tr40', 'tp200', 'doi', 'dcrowd', 'dtop', 'fund7', 'lr', 'oiusd', 'days']); E['te'] = E.t >= S.T_L; return E


def main():
    E = build(); A = E[E.pt == 'усі']; print('LF, база стоп 50 / тейк 100%% / 30 діб: %d угод, на угоду %+.2f%% (навчання %+.2f%%, останній рік %+.2f%%)' % (len(A), A.hold.mean() * 100, A[~A.te].hold.mean() * 100, A[A.te].hold.mean() * 100))
    NM = {'П': 'П: угода вперше +30%', 'М': 'М: угода вперше −20%', 'Ч': 'Ч: 7-ма доба, ще відкрита'}; hits = []
    for pt in ('П', 'М', 'Ч'):
        g = E[E.pt == pt].reset_index(drop=True); te = g.te.values; t = g.t.values
        print('\n%s — %d угод (%.0f%% усіх); якщо тримати як є: %+.2f%% / %+.2f%% (навчання / останній рік)' % (NM[pt], len(g), len(g) / len(A) * 100, g[~g.te].hold.mean() * 100, g[g.te].hold.mean() * 100))
        acts = [('close', 'закрити по ринку')] + ([('tr25', 'трейлінг 25% без тейка'), ('tr40', 'трейлінг 40% без тейка'), ('tp200', 'тейк +200%, стоп у беззбиток')] if pt == 'П' else [])
        for k, nm in acts:
            d = (g[k] - g.hold).values; tt = tdiffw(d, t); ok = d[~te].mean() >= .02 and d[te].mean() >= .02 and tt >= 3
            print('   %-32s %+.2f%% / %+.2f%% | проти «тримати»: %+.2f / %+.2f в.п. (t %+.1f)%s' % (nm, g[~g.te][k].mean() * 100, g[g.te][k].mean() * 100, d[~te].mean() * 100, d[te].mean() * 100, tt, '  ← ЗАРАХОВАНО' if ok else ''))
            if ok:
                hits.append('%s: %s' % (pt, nm))
        print('   за даними в точці — виграш від тримання (підсумок бази − закриття в точці), навчання / останній рік%s:' % ('; у дужках — виграш трейлінгу 25% проти бази' if pt == 'П' else ''))
        for q, nm in FE:
            x = g[q].values; gh = (g.hold - g.close).values; gt = (g.tr25 - g.hold).values; ok = np.isfinite(x)
            if (ok & ~te).sum() < 60 or (ok & te).sum() < 60:
                print('     %-48s мало даних' % nm); continue
            q1, q2 = np.quantile(x[ok & ~te], [1 / 3, 2 / 3]); a = ok & (x <= q1); b = ok & (x >= q2); m = lambda mk, v=gh: v[mk].mean() * 100
            if min((a & ~te).sum(), (b & ~te).sum(), (a & te).sum(), (b & te).sum()) < 20:
                print('     %-48s мало даних у третинах' % nm); continue
            d1 = m(b & ~te) - m(a & ~te); d2 = m(b & te) - m(a & te); tt = tdiff2(gh, t, a, b); bad = a if m(a) < m(b) else b
            hit = d1 * d2 > 0 and abs(tt) >= 3 and m(bad & ~te) <= -2 and m(bad & te) <= -2; ex = ''
            if pt == 'П':
                e1 = m(b & ~te, gt) - m(a & ~te, gt); e2 = m(b & te, gt) - m(a & te, gt); t3 = tdiff2(gt, t, a, b); good = a if m(a, gt) > m(b, gt) else b
                h2 = e1 * e2 > 0 and abs(t3) >= 3 and m(good & ~te, gt) >= 2 and m(good & te, gt) >= 2; ex = ' (трейлінг: низ %+.1f / %+.1f, верх %+.1f / %+.1f, t %+.1f%s)' % (m(a & ~te, gt), m(a & te, gt), m(b & ~te, gt), m(b & te, gt), t3, ' ← ЗАРАХОВАНО' if h2 else '')
                if h2:
                    hits.append('%s: трейлінг за «%s»' % (pt, nm))
            print('     %-48s низ (<= %.3g): %+5.1f / %+5.1f (n %d / %d) | верх (>= %.3g): %+5.1f / %+5.1f (n %d / %d) | t %+.1f%s%s' % (
                nm, q1, m(a & ~te), m(a & te), (a & ~te).sum(), (a & te).sum(), q2, m(b & ~te), m(b & te), (b & ~te).sum(), (b & te).sum(), tt, '  ← ЗАРАХОВАНО' if hit else '', ex))
            if hit:
                hits.append('%s: закривати за «%s»' % (pt, nm))
    print('\nЗараховано:', hits or 'нічого')
    g = E[E.pt == 'П']; fin = g.hold.values
    print('Після точки П (+30%%): до тейка +100%% доходить %.0f%%; закінчує в мінусі %.0f%%; по стопу −50%% %.0f%% | після точки М (−20%%): закінчує в плюсі %.0f%%, по стопу %.0f%%' % (
        (fin >= .95).mean() * 100, (fin < 0).mean() * 100, (fin <= -.48).mean() * 100, (E[E.pt == 'М'].hold > 0).mean() * 100, (E[E.pt == 'М'].hold <= -.48).mean() * 100))


if __name__ == '__main__':
    assert S.CG3; main()
