"""WS2, описово після відкриття перевірки: розбір зарахованих правил — піврічя, концентрація, перетини, сусідні пороги, тривалість."""
import os, pickle, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
from numba import njit
import st_lib as S, ws2_search as W

HB = [S.T_Y2 - 4380, S.T_Y2, S.T_Y2 + 4344, S.T_L, S.T_L + 4344]                # межі піврічь: 05.2024, 11.2024, 05.2025, 11.2025, 05.2026
HN = ['11.23–04.24', '05–10.24', '11.24–04.25', '05–10.25', '11.25–04.26', '05–11.26']


@njit(cache=True)
def dur(h, l, c, i, side, stop, tp, hold):
    e = c[i]; N = len(c); end = min(i + hold, N - 1)
    for j in range(i + 1, end + 1):
        if not (h[j] > 0) or not (l[j] > 0):
            continue
        if side > 0:
            if l[j] <= e * (1 - stop) or h[j] >= e * (1 + tp):
                return j - i
        else:
            if h[j] >= e * (1 + stop) or l[j] <= e * (1 - tp):
                return j - i
    return end - i


def rmask(X, C, rule, extra=None):
    m = np.ones(len(X['r1']), bool)
    for a in rule:
        f, op, th = C[a] if not isinstance(a, tuple) else a
        x = X[f]; m &= (np.nan_to_num(x, nan=np.inf) <= th) if op == '<=' else (np.nan_to_num(x, nan=-np.inf) >= th)
    return m


def main():
    P = pickle.load(open('/tmp/ws2/sel.pkl', 'rb')); C = P['C']; T = pickle.load(open('/tmp/ws2/test.pkl', 'rb'))
    X, O, ci, t, yr, tr, te, tix, base = W.prep(); names = S.all_names(); full = tr | te; half = np.searchsorted(HB, t, side='right')
    l1m = full & (np.nan_to_num(X['om']) >= 0.2) & (np.nan_to_num(X['from_lo90'], nan=-9) >= 0.865) & (np.nan_to_num(X['maxpump90'], nan=9e9) <= 0.895) & (np.nan_to_num(X['lr'], nan=-9) > 0.39)
    l1i = S.dedup_rows(ci, t, np.flatnonzero(l1m), 168); l1set = set(zip(ci[l1i].tolist(), (t[l1i] // 168).tolist()))
    s1m = full & (X['f'] <= -0.05) & (X['f'] >= -0.15) & (X['oi24'] >= 0.15) & (X['r24'] >= 0) & (X['loi'] < np.log10(1.1e7)); s1i = S.dedup_rows(ci, t, np.flatnonzero(s1m), 168)
    s1set = set(zip(ci[s1i].tolist(), (t[s1i] // 168).tolist()))

    def rep(lab, idx, side, e, show_dur=True):
        v = O[side][idx, e].astype(float); x = v - base[side][tix[idx], e]; hh = half[idx]; out = []
        for k in range(6):
            q = hh == k; out.append('%s: %d, %+.1f%% (надл. %+.1f)' % (HN[k], q.sum(), v[q].mean() * 100, x[q].mean() * 100) if q.sum() else '%s: 0' % HN[k])
        s = pd.Series(v).groupby(ci[idx]).agg(['sum', 'count']).sort_values('sum', ascending=False); top = s.head(5)
        rest = v[~np.isin(ci[idx], top.index.values)]
        st, tp, hd = exit_par(side, e)
        print('  %s: %d угод, %+.2f%% на угоду, надлишок %+.2f в.п. (t %.1f) | %s' % (lab, len(v), v.mean() * 100, x.mean() * 100, S.tweek(x, t[idx]), ' | '.join(out)))
        print('     монет %d; 5 найкращих монет дають %.0f%% суми (%s); без них %+.2f%% на угоду; угод на монетах, знятих з торгів: %d (%+.1f%%)'
              % (len(s), top['sum'].sum() / max(v.sum(), 1e-9) * 100, ', '.join('%s %+.0f%%' % (names[k][:-4], r['sum'] * 100) for k, r in top.iterrows()), rest.mean() * 100,
                 int((X['tail'][idx] > 0).sum()), v[X['tail'][idx] > 0].mean() * 100 if (X['tail'][idx] > 0).any() else np.nan))
        ov = np.mean([(a, b) in (l1set if side > 0 else s1set) or (a, b - 1) in (l1set if side > 0 else s1set) or (a, b + 1) in (l1set if side > 0 else s1set) for a, b in zip(ci[idx].tolist(), (t[idx] // 168).tolist())])
        msg = '     перетин із %s (та сама монета, ±1 тиждень): %.0f%% угод' % ('L1' if side > 0 else 'S1b/v2', ov * 100)
        if show_dur and tp is not None:
            ds = []
            for c_, g in pd.DataFrame({'ci': ci[idx], 't': t[idx]}).groupby('ci'):
                df = S.load_st(names[c_]); df = df.loc[:df.c.last_valid_index()]; t0 = int(df.index[0]); h, l, c = (df[k].values.astype(np.float64) for k in ('h', 'l', 'c'))
                ds += [dur(h, l, c, int(tt) - t0, side, st, tp, hd) for tt in g.t.values]
            d = np.mean(ds) / 24; msg += ' | тримає в середньому %.1f доби → %+.2f%% на день позиції; угод на тиждень (ост. рік) %.1f → одночасно ~%.0f позицій' % (d, v.mean() * 100 / d, (hh >= 4).sum() / 53.0, (hh >= 4).sum() / 53.0 * d / 7)
        print(msg)

    def exit_par(side, e):
        ST, TP = (S.L_ST, S.L_TP) if side > 0 else (S.S_ST, S.S_TP); nT, nH = len(TP), len(S.HOLDS)
        if e >= len(ST) * nT * nH:
            return None, None, None
        return float(ST[e // (nT * nH)]), float(TP[(e // nH) % nT]), int(S.HOLDS[e % nH])

    print('ДОВІДКА в тому ж рушії (вхід кожні 6 год):')
    rep('L1 (як у боті), стоп 30 / тейк 100% / 30 діб', l1i, 1, S.exit_index(1, 0.3, 1.0, 720))
    rep('S1b з OI < $11 млн, вхід по ринку, стоп 10 / тейк 15% / 3 доби', s1i, -1, S.exit_index(-1, 0.10, 0.15, 72))
    for r in T:
        if not (r['ok'] or (r['side'] < 0 and r['T_n'] >= 50 and r['T_m'] > 0.15)):
            continue
        print('\n%s | %s | %s' % ('ЛОНГ' if r['side'] > 0 else 'ШОРТ', W.rname(r['rule'], C), S.exit_names(r['side'])[r['e']]))
        m = full & rmask(X, C, r['rule']); idx = S.dedup_rows(ci, t, np.flatnonzero(m), 168); rep('усі періоди', idx, r['side'], r['e'])
    pickle.dump(dict(l1i=l1i, s1i=s1i), open('/tmp/ws2/deep_ref.pkl', 'wb'))


if __name__ == '__main__':
    main()
