"""FLUSH (HYPOTHESES.md 15.12.2026): стан у годину стопа L1 і повторний вхід. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/flush_run.py"""
import os, pickle, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, lstop6_run as X

USD = 750.

if __name__ == '__main__':
    REC = pickle.load(open('/tmp/ws3/lstop6_rec.pkl', 'rb')); names = S.all_names(); btc = S.load_st('BTCUSDT'); bc = btc.c; rows = []; cache = {}
    for r in REC:
        pnl, tx, why = X.sim(r, .34)
        if why != 'стоп':
            continue
        e = r['e']; L = r['Ls']; js = int(((L > 0) & (L <= e * .66)).argmax()); tau = r['ti'] + js + 1; s = names[r['ci']]
        if s not in cache:
            cache = {s: S.load_st(s)}
        d = cache[s]; p = d.index.searchsorted(tau)
        if p >= len(d) or d.index[p] != tau:
            p = d.index.searchsorted(tau - 1) + 1                         # індексація рядків: підстрахуватись
            if p >= len(d):
                continue
        c = d.c.values; h = d.h.values; l = d.l.values; oi = d.oi.values; fr = np.nan_to_num(d.fr.values)
        above = np.flatnonzero(L[:js] > e * .85); k = above[-1] if len(above) else -1
        F1 = (js - k) <= 6; F2 = bool(np.isfinite(oi[p]) and np.isfinite(oi[p - 6]) and oi[p - 6] > 0 and oi[p] / oi[p - 6] - 1 <= -.15); F3 = c[p] >= e * .66 * 1.05
        b = bc.reindex([tau, tau - 24]).values; F4 = bool(np.isfinite(b).all() and b[0] / b[1] - 1 <= -.04)
        rec7 = bool((h[p + 1:p + 169] >= e).any())
        e2 = c[p]; end = min(p + 720, len(c) - 1); lo = l[p + 1:end + 1]; hi = h[p + 1:end + 1]; ms = lo <= e2 * .66; mt = hi >= 2 * e2; a = int(ms.argmax()) if ms.any() else 10**9; t_ = int(mt.argmax()) if mt.any() else 10**9
        if end - p < 24:
            continue
        if a < 10**9 and a <= t_:
            j, px, w2 = a, e2 * .66, 'стоп'
        elif t_ < 10**9:
            j, px, w2 = t_, 2 * e2, 'тейк'
        else:
            j, px, w2 = end - p - 1, c[end], 'час'
        fund = -fr[p + 1:p + j + 2].sum()                                    # лонг платить додатний фандинг
        p2 = USD * (px / e2 - 1) - S.COST * USD + USD * fund - (S.SLIP * USD if w2 == 'стоп' else 0)
        rows.append((r['t'] >= S.T_L, F1, F2, F3, F4, rec7, p2, w2, c[p] / (e * .66) - 1, s, tau))
    A = pd.DataFrame(rows, columns=['last', 'F1', 'F2', 'F3', 'F4', 'rec7', 'p2', 'w2', 'cl', 's', 'tau'])
    def line(lab, g):
        f = lambda x: ('%d: $%+.0f' % (len(x), x.p2.mean())) if len(x) else '0'
        print('%-28s подій %3d | повернулась вище первинного входу за 7 діб: %.0f%% | повторний вхід $%+.0f на угоду (стопів %.0f%%, тейків %.0f%%) | навчання %s | останній рік %s' % (
            lab, len(g), g.rec7.mean() * 100 if len(g) else 0, g.p2.mean() if len(g) else 0, (g.w2 == 'стоп').mean() * 100 if len(g) else 0, (g.w2 == 'тейк').mean() * 100 if len(g) else 0, f(g[~g['last']]), f(g[g['last']])))
    line('усі стопи L1', A)
    for k, lab in (('F1', 'швидко (<= 6 год)'), ('F2', 'змили плече (OI −15%)'), ('F3', 'голка (закрилась вище)'), ('F4', 'ринок (BTC −4%)')):
        line(lab + ': так', A[A[k]]); line(lab + ': ні', A[~A[k]])
    line('швидко + голка', A[A.F1 & A.F3]); line('змили + голка', A[A.F2 & A.F3])
    for s in ('EDENUSDT', 'ATUSDT'):
        print(s, A[A.s == s][['F1', 'F2', 'F3', 'F4', 'rec7', 'p2', 'w2']].round(0).to_dict('records'))
