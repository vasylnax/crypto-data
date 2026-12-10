"""RR-2: лонг L1 як його веде бот — портфель зі слотами. Усі умови щогодини, без повторного входу поки позиція відкрита, пауза 7 діб по монеті, до SLOTS позицій по USD.
Стоп 30 / тейк 100% / 30 діб, годинна модель зшитих даних. Потрібен /tmp/ws2/h*.npz."""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
import st_lib as S, l1a_run as A

SLOTS, USD = int(os.environ.get('L1_SLOTS', '8')), 500.0


def main():
    H = A.load(); names = S.all_names(); m = A.mask(H); G = H[m]; rows = []
    for ci, g in G.groupby('ci'):
        df = S.load_st(names[ci]); df = df.loc[:df.c.last_valid_index()]; t0 = int(df.index[0]); tail = bool(g['tail'].iloc[0] > 0)
        h, l, c = (df[k].values.astype(np.float64) for k in ('h', 'l', 'c')); P = np.cumsum(df.fr.values.astype(np.float64))
        for t, per, x1, qv in zip(g.t.values, g.per.values, g.x1.values, g.lqv.values):
            r, jx = A.tool(h, l, c, P, int(t) - t0, 0.30, 1.0, 0, 0, 0, 0, 0, 720, S.COST, S.SLIP, tail)
            if jx >= 0:
                rows.append((int(t), ci, per, r, jx + t0, x1 - (H.o1.values[0] * 0), qv))
    Cn = pd.DataFrame(rows, columns=['t', 'ci', 'per', 'r', 'tx', 'x', 'lqv']).sort_values(['t', 'lqv'], ascending=[True, False]).reset_index(drop=True)
    print('годин із сигналом L1: %d, монет %d' % (len(Cn), Cn.ci.nunique()))
    for slots in (SLOTS, 10 ** 6):
        opn = {}; last = {}; tr = []; missed = 0
        for t, ci, per, r, tx, x, _ in Cn.itertuples(index=False):
            for k in [k for k, v in opn.items() if v <= t]:
                del opn[k]
            if ci in opn or t < last.get(ci, -10 ** 9) + 168:
                continue
            if len(opn) >= slots:
                missed += 1; continue
            opn[ci] = tx; last[ci] = t; tr.append((t, ci, per, r, tx, len(opn)))
        T = pd.DataFrame(tr, columns=['t', 'ci', 'per', 'r', 'tx', 'open'])
        lab = 'слотів %d' % slots if slots < 10 ** 5 else 'без обмеження слотів'
        print('\n== %s: %d угод, %+.2f%% на угоду (без 5 найкращих %+.2f%%), плюсових %.0f%%, тримає %.1f доби, одночасно в середньому %.1f; годин-сигналів пропущено через зайняті слоти: %d =='
              % (lab, len(T), T.r.mean() * 100, T.r.sort_values().iloc[:-5].mean() * 100, (T.r > 0).mean() * 100, (T.tx - T.t).mean() / 24, T.open.mean(), missed))
        for k, (nm, _, _) in enumerate(A.PER):
            e = T[T.per == k]
            if len(e):
                print('   %-44s %4d угод %+6.2f%% на угоду, $%+.0f разом' % (nm, len(e), e.r.mean() * 100, e.r.sum() * USD))
        nw = T[T.per.isin(A.NEWP)]; sn = T[~T.per.isin(A.NEWP)]
        print('   НОВІ вікна: %d угод %+.2f%% на угоду ($%+.0f на угоду) | БАЧЕНІ: %d угод %+.2f%% ($%+.0f)' % (len(nw), nw.r.mean() * 100, nw.r.mean() * USD, len(sn), sn.r.mean() * 100, sn.r.mean() * USD))
        if slots < 10 ** 5:
            T['mon'] = pd.to_datetime(T.tx * 3600, unit='s').dt.strftime('%Y-%m'); mm = T.groupby('mon').r.agg(['sum', 'count']); mm['usd'] = mm['sum'] * USD
            print('   по місяцях закриття, $: ' + ' '.join('%s:%+.0f(%d)' % (k[2:], v.usd, v['count']) for k, v in mm.iterrows()))
            y = mm[mm.index >= '2025-11']; print('   останні 13 міс. (з 11.2025): $%+.0f на місяць у середньому, у плюсі %d з %d; з 01.2025: $%+.0f на місяць, у плюсі %d з %d'
                                                 % (y.usd.mean(), (y.usd > 0).sum(), len(y), mm[mm.index >= '2025-01'].usd.mean(), (mm[mm.index >= '2025-01'].usd > 0).sum(), (mm.index >= '2025-01').sum()))
            E = T.sort_values('tx'); eq = (E.r * USD).cumsum().values; dd = (np.maximum.accumulate(eq) - eq).max(); print('   найбільша просадка від піку: $%.0f; підсумок $%+.0f' % (dd, eq[-1]))
            # умова зупинки бота: >= 20 угод і (середнє < 0 або сума <= −$1000), старт із першого числа кожного місяця
            fs = []
            for mon in sorted(set(pd.to_datetime(T.t * 3600, unit='s').dt.strftime('%Y-%m'))):
                st = int(pd.Timestamp(mon + '-01').timestamp()) // 3600; e = T[T.t >= st].sort_values('tx'); cs = (e.r * USD).cumsum().values; n = np.arange(1, len(e) + 1)
                hit = np.flatnonzero(((n >= 20) & (cs / n < 0)) | (cs <= -1000))
                if len(hit):
                    k = hit[0]; fs.append('%s: зупинка після %d угод на $%+.0f (далі без зупинки було б $%+.0f)' % (mon, k + 1, cs[k], cs[-1] - cs[k]))
            print('   умова зупинки (20 угод із середнім < 0 або −$1000) спрацювала б при старті в %d із %d місяців:' % (len(fs), T.t.pipe(lambda s: pd.to_datetime(s * 3600, unit='s').dt.strftime('%Y-%m')).nunique()))
            for f in fs:
                print('      ' + f)
            T.to_pickle('/tmp/ws2/l1_port.pkl')


if __name__ == '__main__':
    main()
