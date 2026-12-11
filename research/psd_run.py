"""PSD (HYPOTHESES.md 11.12.2026): PS — контрольна точка +25% проти нас: вийти чи тримати. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/psd_run.py"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
import st_lib as S, ws2_search as W

CP = float(os.environ.get('PSD_CP', '0.25'))


def main():
    X, O, ci, t, yr, tr, te, tix, base = W.prep(); full = tr | te; names = S.all_names()
    ge = lambda f, th: np.nan_to_num(X[f], nan=-np.inf) >= th; le = lambda f, th: np.nan_to_num(X[f], nan=np.inf) <= th
    idx = S.dedup_rows(ci, t, np.flatnonzero(full & ge('dtop24', 0.2069) & le('snet24', -0.04195) & ge('npump90', 3)), 168); e = S.exit_index(-1, 0.5, 0.15, 336); v = O[-1][idx, e].astype(float); rows = []
    for c_, g in pd.DataFrame({'ci': ci[idx], 't': t[idx], 'k': np.arange(len(idx))}).groupby('ci'):
        df = S.load_st(names[c_]); df = df.loc[:df.c.last_valid_index()]; t0 = int(df.index[0]); n = len(df)
        h, l, c, oi, cr, tp_, fl, fr, qv, sn, sq = (df[q].values.astype(np.float64) for q in ('h', 'l', 'c', 'oi', 'crowd', 'toppos', 'flast', 'fr', 'qv', 'snet', 'sqv'))
        q24 = pd.Series(qv).rolling(24, min_periods=12).sum().values; s24 = (pd.Series(sn).rolling(24, min_periods=12).sum() / pd.Series(sq).rolling(24, min_periods=12).sum()).values
        for t_, k in zip(g.t.values, g.k.values):
            i = int(t_) - t0; en = c[i]; j = -1
            for q in range(i + 1, min(i + 337, n)):
                if not (h[q] > 0):
                    continue
                if h[q] >= en * 1.5 or l[q] <= en * 0.85:
                    if h[q] >= en * (1 + CP) and h[q] >= en * 1.5:
                        j = q                                    # за одну годину і +25%, і +50%: вийти вчасно неможливо
                    break
                if h[q] >= en * (1 + CP):
                    j = q; break
            if j < 0:
                continue
            fs = fr[i + 1:j + 1].sum()
            rows.append(dict(k=k, t=int(t_), yr=int(yr[idx][k]), hold=v[k], exit=-CP - S.COST - S.SLIP + fs, same=bool(h[j] >= en * 1.5), hrs=j - i, doi=oi[j] / oi[i] - 1 if oi[i] > 0 else np.nan, crowd=cr[j], dcrowd=cr[j] - cr[i],
                             dtop=tp_[j] - tp_[i], f=fl[j] * 100, fsum=fs * 100, vrel=q24[j] / q24[i] if q24[i] > 0 else np.nan, snet=s24[j], r24=c[j] / c[j - 24] - 1 if j >= 24 and c[j - 24] > 0 else np.nan,
                             lcap=float(X['lcap'][idx][k]), om=float(X['om'][idx][k])))
    D = pd.DataFrame(rows); D = D[~D.same]; a = D[D.yr < 2]; b = D[D.yr == 2]
    print('PS: %d угод; до +%d%% проти нас дійшли %d (навчання %d, останній рік %d). З них потім: стоп %d (%.0f%%), тейк %d (%.0f%%), вихід за часом %d'
          % (len(idx), CP * 100, len(D), len(a), len(b), (D.hold <= -0.45).sum(), (D.hold <= -0.45).mean() * 100, (D.hold > 0.1).sum(), (D.hold > 0.1).mean() * 100, ((D.hold > -0.45) & (D.hold <= 0.1)).sum()))
    for lab, z in (('навчання', a), ('останній рік', b)):
        print('  %-13s тримати далі: %+6.1f%% на угоду | вийти в цій точці: %+6.1f%% | різниця %+5.1f в.п.' % (lab, z.hold.mean() * 100, z.exit.mean() * 100, (z.hold - z.exit).mean() * 100))
    NM = dict(hrs='годин від входу', doi='зміна OI від входу', crowd='ratio натовпу зараз', dcrowd='зміна ratio натовпу', dtop='зміна ratio топ-трейдерів', f='фандинг зараз, %', fsum='сума фандингу від входу, %', vrel='обсяг за добу / на вході',
              snet='чисті покупки на споті за добу', r24='ціна за останні 24 год', lcap='log10 капіталізації на вході', om='OI/кап. на вході')
    sel = []; print('\nНавчання, по третинах (угод: тримати / вийти, %):')
    for f, nm in NM.items():
        z = a.dropna(subset=[f]); q = z[f].quantile([1 / 3, 2 / 3]).values; parts = []
        for lab, m, cond in (('низ', z[f] <= q[0], ('<=', q[0])), ('середина', (z[f] > q[0]) & (z[f] < q[1]), None), ('верх', z[f] >= q[1], ('>=', q[1]))):
            y = z[m]; parts.append('%s %d: %+.0f / %+.0f' % (lab, len(y), y.hold.mean() * 100, y.exit.mean() * 100))
            if cond and len(y) >= 25 and y.hold.mean() <= y.exit.mean() - 0.03:
                sel.append((f, cond, (y.hold.mean() - y.exit.mean()), len(y)))
        print('  %-34s %s' % (nm, ' | '.join(parts)))
    print('\nПЕРЕВІРКА (останній рік):' if sel else '\nНа навчанні немає третини, де «тримати» гірше за «вийти» на 3 в.п. — перевірку не відкриваю.')
    for f, (op, th), d, n in sorted(sel, key=lambda s: s[2]):
        z = b.dropna(subset=[f]); y = z[z[f] <= th] if op == '<=' else z[z[f] >= th]; ok = len(y) >= 12 and y.hold.mean() < y.exit.mean()
        rest = pd.concat([a, b]); k = (rest[f] <= th) if op == '<=' else (rest[f] >= th)
        print('  %-34s %s %-8.3g навчання %d угод: тримати гірше на %.1f в.п. | останній рік %d угод: тримати %+.1f%% / вийти %+.1f%% → %s'
              % (NM[f], op, th, n, -d * 100, len(y), y.hold.mean() * 100 if len(y) else float('nan'), y.exit.mean() * 100 if len(y) else float('nan'), 'ЗАРАХОВАНО' if ok else 'ні'))
        if ok:
            gain = (np.where(k, rest.exit, rest.hold) - rest.hold).sum() / len(idx) * 100; print('      якби виходити за цією умовою: +%.2f в.п. на кожну угоду PS (усі три роки)' % gain)
    D.to_pickle('/tmp/ws3/psd.pkl')


if __name__ == '__main__':
    main()
