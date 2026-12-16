"""SQUP (HYPOTHESES.md 16.12.2026): монета сильно росте, а натовп і топи в шорті. ST_SUP=cg3 python3 research/squp_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S

def out(c, h, l, i):
    e = c[i]; H = h[i + 1:i + 721] / e - 1; L = l[i + 1:i + 721] / e - 1; u = np.flatnonzero(H >= .3); d = np.flatnonzero(L <= -.3); uu = u[0] if len(u) else 10**9; dd = d[0] if len(d) else 10**9
    return (c[i + 168] / e - 1, c[i + 720] / e - 1, 0 if uu == dd == 10**9 else (1 if uu < dd else -1), H.max() >= .5, H.max() >= 1.0, L.min())

if __name__ == '__main__':
    R = {'ПОДІЯ: росте, усі в шорті': [], 'K1: росте, натовп у лонгах': [], 'K2: усі з ростом +50% за 7 діб': []}; names = S.all_names(); ex = []
    for sym in names:
        d = S.load_st(sym); c = d.c.values; h = d.h.values; l = d.l.values; n = len(c)
        if n < 1100:
            continue
        qv = pd.Series(d.qv.values).rolling(24).sum().values; cr = d.crowd.values; tp = d.toppos.values; t = d.index.values; last = {k: -10**9 for k in R}
        for i in range(168, n - 721, 24):
            if not (c[i] / c[i - 168] - 1 >= .5 and qv[i] >= 2e6):
                continue
            ks = ['K2: усі з ростом +50% за 7 діб']
            if np.isfinite(cr[i]) and np.isfinite(tp[i]):
                if cr[i] <= .6 and tp[i] <= .85:
                    ks.append('ПОДІЯ: росте, усі в шорті')
                if cr[i] >= 1.0:
                    ks.append('K1: росте, натовп у лонгах')
            for k in ks:
                if i - last[k] >= 168:
                    last[k] = i; o = out(c, h, l, i); R[k].append((t[i], *o))
                    if k.startswith('ПОДІЯ'):
                        ex.append((sym, pd.Timestamp(int(t[i]) * 3600, unit='s').strftime('%d.%m.%y'), cr[i], tp[i], c[i] / c[i - 168] - 1, o[0], o[1], o[5]))
    for k, v in R.items():
        a = np.array(v, float); mid = np.median(a[:, 0]); f = a[:, 3]
        print('%-32s подій %4d | 7 діб: середня %+.0f%%, медіана %+.0f%%, плюсових %.0f%% | 30 діб: середня %+.0f%%, медіана %+.0f%%, плюсових %.0f%% (половини періоду %.0f%% / %.0f%%) | спершу +30%%: %.0f%%, спершу −30%%: %.0f%% | ще +50%%: %.0f%%, ще +100%%: %.0f%% | найглибша просадка за 30 діб (медіана) %.0f%%' % (
            k, len(a), a[:, 1].mean() * 100, np.median(a[:, 1]) * 100, (a[:, 1] > 0).mean() * 100, a[:, 2].mean() * 100, np.median(a[:, 2]) * 100, (a[:, 2] > 0).mean() * 100, (a[a[:, 0] < mid, 2] > 0).mean() * 100, (a[a[:, 0] >= mid, 2] > 0).mean() * 100,
            (f > 0).mean() * 100, (f < 0).mean() * 100, a[:, 4].mean() * 100, a[:, 5].mean() * 100, np.median(a[:, 6]) * 100))
    E = pd.DataFrame(ex, columns=['s', 'дата', 'рахунки', 'топи', 'r7', 'далі 7д', 'далі 30д', 'мін 30д']); print('монет у події', E.s.nunique(), '| найчастіші:', E.s.value_counts().head(8).to_dict())
    print(E.sort_values('далі 30д').iloc[np.r_[0:4, -4:0]].round(2).to_string(index=False))
    for sym in ('TRBUSDT', 'PIPPINUSDT', 'BTWUSDT'):
        if sym not in names:
            print(sym, 'немає в даних'); continue
        d = S.load_st(sym); c = d.c; r30 = c / c.shift(720) - 1; i = int(np.nanargmax(r30.values)); a = max(0, i - 720); w = d.iloc[a:i + 1]; f = lambda x: pd.Timestamp(int(x) * 3600, unit='s').strftime('%d.%m.%y')
        post = d.iloc[i:i + 721]
        print('%s: найсильніші 30 діб %s–%s: ціна %.4g → %.4g (%+.0f%%); рахунки л/ш медіана %.2f (мін %.2f), топи медіана %.2f (мін %.2f); фандинг за ці 30 діб сума %+.1f%% | далі за 30 діб: макс %+.0f%%, мін %+.0f%%, кінець %+.0f%% | останнє в даних (%s): ціна %.4g, рахунки %.2f, топи %.2f' % (
            sym, f(d.index[a]), f(d.index[i]), c.iloc[a], c.iloc[i], r30.iloc[i] * 100, w.crowd.median(), w.crowd.min(), w.toppos.median(), w.toppos.min(), np.nansum(w.fr.values) * 100,
            (post.h.max() / c.iloc[i] - 1) * 100, (post.l.min() / c.iloc[i] - 1) * 100, (post.c.iloc[-1] / c.iloc[i] - 1) * 100, f(d.index[-1]), c.iloc[-1], d.crowd.iloc[-1], d.toppos.iloc[-1]))
