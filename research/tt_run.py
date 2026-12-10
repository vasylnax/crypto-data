"""TT (HYPOTHESES.md 10.12.2026): шорт «топ-трейдери в лонгах» + один фільтр, мірило — надлишок над «шорт будь-чого» в ту саму годину.
Потрібна панель /tmp/panel.npz (research/search_run.py build). Запуск: python3 research/tt_run.py"""
import math, os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
import search_run as S

TRADFI = {s + 'USDT' for s in 'PAXG XAUT XAU XAG XPT XPD COPPER NATGAS AAPL AMD AMZN ARM AVGO BABA COIN CRCL GME GOOGL HOOD IBM INTC META MSFT MSTR MU NFLX NVDA ORCL PLTR QCOM QQQ SMCI SNDK SPY TSLA TSM UBER XOM'.split()}
XI = 3                                                         # X4: стоп 20 / тейк 40 / 168 год, шорт


def main():
    X, O, M, names = S.panel(); ci, tt, yy = M[:, 0], M[:, 1], M[:, 2]
    crypto = ~np.isin(names[ci], list(TRADFI))
    v_all = O[:, XI].astype(np.float64); ok = crypto & np.isfinite(v_all)
    B = pd.Series(v_all[ok]).groupby(tt[ok]).mean()            # «шорт будь-чого» у цю годину
    base_h = B.reindex(tt).values

    def ev(rows, m):
        idx = S.dedup(rows[np.flatnonzero(m)], ci, tt, 72); v = v_all[idx]; e = v - base_h[idx]; g = np.isfinite(v) & np.isfinite(e)
        idx, v, e = idx[g], v[g], e[g]
        if len(idx) < 10:
            return idx, None
        wk = tt[idx] // 168; u, inv = np.unique(wk, return_inverse=True); ws = np.bincount(inv, weights=e)
        tw = ws.mean() / (ws.std(ddof=1) / math.sqrt(len(ws))) if len(ws) > 2 and ws.std() > 0 else np.nan
        return idx, dict(n=len(idx), mean=v.mean() * 100, ex=e.mean() * 100, t_w=tw, y0=e[yy[idx] == 0].mean() * 100 if (yy[idx] == 0).any() else np.nan,
                         y1=e[yy[idx] == 1].mean() * 100 if (yy[idx] == 1).any() else np.nan, win=(v > 0).mean() * 100)

    tr = np.flatnonzero((yy < 2) & crypto); te = np.flatnonzero((yy == 2) & crypto)
    C = [c for c in S.conditions(X, np.flatnonzero(yy < 2)) if c[0] not in ('toppos', 'dtop24')]
    base_tr = X['toppos'][tr] >= 2.76
    _, b = ev(tr, base_tr); print('база (лише крипто) на навчанні:', {k: round(v, 2) for k, v in b.items()})
    res = []
    for k, c in enumerate(C):
        m = base_tr & S.cmask(X, c, tr); idx, d = ev(tr, m)
        if d and d['n'] >= 300 and d['y0'] >= 1.0 and d['y1'] >= 1.0:
            res.append((k, d, set(idx.tolist())))
    res.sort(key=lambda r: -r[1]['t_w']); sel = []
    for k, d, s in res:
        if any(len(s & s2) > 0.5 * min(len(s), len(s2)) for _, _, s2 in sel):
            continue
        sel.append((k, d, s))
        if len(sel) == 5:
            break
    print('фільтрів пройшли вимоги на навчанні: %d із %d' % (len(res), len(C)))
    base_te = X['toppos'][te] >= 2.76; _, bt = ev(te, base_te)
    print('база (лише крипто) на перевірці:', {k: round(v, 2) for k, v in bt.items()})
    mid = np.median(tt[te]); rows = []
    for k, d, _ in sel:
        idx, e = ev(te, base_te & S.cmask(X, C[k], te))
        if e:
            ex = v_all[idx] - base_h[idx]; h1, h2 = ex[tt[idx] < mid].mean() * 100, ex[tt[idx] >= mid].mean() * 100
            ok_ = e['mean'] >= 1.0 and e['ex'] >= 0.7 and e['t_w'] >= 2 and h1 > 0 and h2 > 0
            weeks = (tt[te].max() - tt[te].min()) / 168
        rows.append(dict(filter=S.cname(C[k]), tr_n=d['n'], tr_mean=round(d['mean'], 2), tr_ex=round(d['ex'], 2), tr_tw=round(d['t_w'], 1),
                         te_n=e['n'] if e else 0, te_week=round(e['n'] / weeks, 1) if e else 0, te_mean=round(e['mean'], 2) if e else None, te_ex=round(e['ex'], 2) if e else None,
                         te_tw=round(e['t_w'], 1) if e else None, h1=round(h1, 2) if e else None, h2=round(h2, 2) if e else None, win=round(e['win']) if e else None,
                         ok='ТАК' if e and ok_ else ''))
    T = pd.DataFrame(rows); pd.set_option('display.width', 250); pd.set_option('display.max_colwidth', 60)
    print(T.to_string(index=False)); pd.to_pickle(T, '/tmp/tt_res.pkl')


if __name__ == '__main__':
    main()
