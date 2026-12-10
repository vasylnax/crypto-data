"""CG3 (HYPOTHESES.md 11.12.2026): L1 і LF з історичною капіталізацією за три роки, включно зі зниклими монетами. Запуск: ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/cg3_run.py"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
import st_lib as S, l1a_run as A, ws2_search as W

CUT = A.D(2025, 12, 11)                                                        # до цієї дати капіталізація раніше була наближена


def verdict(v, x, t):
    v = np.asarray(v, float); x = np.asarray(x, float)
    if len(v) < 40:
        return 'замало угод (%d)' % len(v)
    tx = S.tweek(x, t); w3 = np.sort(v)[:-3].mean()
    if v.mean() >= 0.05 and x.mean() > 0 and tx >= 2 and w3 > 0:
        return 'ПІДТВЕРДЖЕНО'
    if v.mean() <= 0 or x.mean() <= 0:
        return 'СУПЕРЕЧИТЬ'
    return 'нейтрально'


def main():
    assert S.CG3, 'потрібно ST_SUP=cg3'
    H = A.load(); names = S.all_names(); EB = A.ev_bot(H, A.mask(H)); EB = EB.assign(s=[names[i] for i in EB.ci])
    print('== L1 як у боті, стоп 30 / тейк 100% / 30 діб, капіталізація історична (CoinGecko, зі зниклими монетами) ==')
    for k in range(len(A.PER)):
        print(A.line(A.PER[k][0].split(' (')[0], EB[EB.per == k], 'o1', top=3))
    old = EB[EB.t < CUT].dropna(subset=['o1']); new = EB[EB.t >= CUT].dropna(subset=['o1'])
    print(A.line('ДО 11.12.2025 (раніше кап. була наближена)', old, 'o1', top=3)); print(A.line('після 11.12.2025 (бачений рік)', new, 'o1', top=3)); print(A.line('УСІ три роки', EB, 'o1', top=5))
    print('  ВЕРДИКТ L1 на періоді до 11.12.2025: %s' % verdict(old.o1, old.x1, old.t))
    for y, a, b in (('11.2023–10.2024', A.D(2023, 11, 1), A.D(2024, 11, 1)), ('11.2024–10.2025', A.D(2024, 11, 1), A.D(2025, 11, 1)), ('11.2025–11.2026', A.D(2025, 11, 1), A.D(2027, 1, 1))):
        print(A.line('рік ' + y, EB[(EB.t >= a) & (EB.t < b)], 'o1', top=3))
    print(A.line('те саме, 14 діб, до 11.12.2025', old, 'o0', top=3)); print(A.line('тейк 200% / 30 діб, до 11.12.2025', old, 'o3', top=3))
    dl = old[old['tail'] > 0]; print('  угод на монетах, знятих з торгів (до 11.12.2025): %d, %+.2f%% на угоду; монети: %s' % (len(dl), dl.o1.mean() * 100 if len(dl) else float('nan'), ', '.join(sorted(set(x[:-4] for x in dl.s)))))
    g = old.groupby('s').o1.agg(['sum', 'count']).sort_values('sum', ascending=False); print('  до 11.12.2025: монет %d; 5 найкращих монет дають %.0f%% суми (%s); без них %+.2f%% на угоду'
          % (len(g), g['sum'].head(5).sum() / old.o1.sum() * 100, ', '.join('%s %+.0f%%' % (s[:-4], r['sum'] * 100) for s, r in g.head(5).iterrows()), old[~old.s.isin(g.head(5).index)].o1.mean() * 100))
    print('  пороги OI/кап. на періоді до 11.12.2025 (як у боті): ' + ' | '.join('%.2f: %d угод %+.1f%%' % (th, len(e), e.mean() * 100) for th, e in ((th, A.ev_bot(H[H.t < CUT], A.mask(H[H.t < CUT], om=th)).o1.dropna()) for th in (0.15, 0.2, 0.25, 0.3, 0.4))))
    EB.to_pickle('/tmp/ws3/l1_events_bot.pkl')
    # портфель із 8 слотами на всіх трьох роках
    m = A.mask(H); rows = []
    for ci, gg in H[m].groupby('ci'):
        df = S.load_st(names[ci]); df = df.loc[:df.c.last_valid_index()]; t0 = int(df.index[0]); tail = bool(gg['tail'].iloc[0] > 0)
        h, l, c = (df[k].values.astype(np.float64) for k in ('h', 'l', 'c')); P = np.cumsum(df.fr.values.astype(np.float64))
        for t, qv in zip(gg.t.values, gg.lqv.values):
            r, jx = A.tool(h, l, c, P, int(t) - t0, 0.30, 1.0, 0, 0, 0, 0, 0, 720, S.COST, S.SLIP, tail)
            if jx >= 0:
                rows.append((int(t), ci, r, jx + t0, qv))
    C = pd.DataFrame(rows, columns=['t', 'ci', 'r', 'tx', 'lqv']); rng = np.random.default_rng(5)

    def sim(Cs, slots=8):
        opn = {}; last = {}; tr = []
        for t, ci, r, tx in zip(Cs.t.values, Cs.ci.values, Cs.r.values, Cs.tx.values):
            for k in [k for k, v in opn.items() if v <= t]:
                del opn[k]
            if ci in opn or t < last.get(ci, -10 ** 9) + 168 or len(opn) >= slots:
                continue
            opn[ci] = tx; last[ci] = t; tr.append((t, r, tx))
        return pd.DataFrame(tr, columns=['t', 'r', 'tx'])
    T = sim(C.sort_values(['t', 'lqv'], ascending=[True, False])); R = [sim(C.assign(u=rng.random(len(C))).sort_values(['t', 'u'])) for _ in range(20)]
    f = lambda X, a, b: X.r[(X.t >= a) & (X.t < b)]
    print('\n== Портфель L1, 8 слотів по $500 (у дужках — медіана 20 випадкових порядків) ==')
    for lab, a, b in (('до 11.12.2025', 0, CUT), ('після 11.12.2025', CUT, 10 ** 9), ('усі три роки', 0, 10 ** 9)):
        v = f(T, a, b); md = [f(X, a, b) for X in R]
        print('  %-18s %4d угод %+6.2f%% на угоду, $%+.0f (медіана: %+.2f%% на угоду, $%+.0f)' % (lab, len(v), v.mean() * 100, v.sum() * 500, np.median([x.mean() for x in md]) * 100, np.median([x.sum() for x in md]) * 500))
    T['mon'] = pd.to_datetime(T.tx * 3600, unit='s').dt.strftime('%Y-%m'); mm = (T.groupby('mon').r.sum() * 500)
    print('  по місяцях закриття, $: ' + ' '.join('%s:%+.0f' % (k[2:], v) for k, v in mm.items())); print('  місяців у плюсі %d з %d; до 12.2025: %d з %d' % ((mm > 0).sum(), len(mm), (mm[mm.index < '2025-12'] > 0).sum(), (mm.index < '2025-12').sum()))
    E = T.sort_values('tx'); eq = (E.r * 500).cumsum().values; print('  найбільша просадка від піку: $%.0f' % (np.maximum.accumulate(eq) - eq).max())

    print('\n== LF: OI <= $3.454 млн, кап. <= $102.3 млн, фандинг 7 діб >= 0.287%; стоп 50 / тейк 100% / 30 діб ==')
    X, O, ci, t, yr, tr, te, tix, base = W.prep(); full = tr | te; e = S.exit_index(1, 0.5, 1.0, 720)
    m = full & (np.nan_to_num(X['loi'], nan=np.inf) <= 6.5383) & (np.nan_to_num(X['lcap'], nan=np.inf) <= 8.01) & (np.nan_to_num(X['fsum168'], nan=-np.inf) >= 0.287)
    idx = S.dedup_rows(ci, t, np.flatnonzero(m), 168); v = O[1][idx, e].astype(float); x = v - base[1][tix[idx], e]; tt = t[idx]
    for lab, q in (('11.2023–10.2024', tt < S.T_Y2), ('11.2024–10.2025', (tt >= S.T_Y2) & (tt < S.T_L)), ('ДО 11.12.2025', tt < CUT), ('після 11.12.2025', tt >= CUT), ('усі', tt > 0)):
        if q.sum():
            print('  %-18s %4d угод %+6.2f%% на угоду | без 3 найкращих %+6.2f%% | плюсових %2.0f%% | надлишок %+6.2f в.п. (t %.1f) | на знятих з торгів: %d угод %+.1f%%'
                  % (lab, q.sum(), v[q].mean() * 100, np.sort(v[q])[:-3].mean() * 100, (v[q] > 0).mean() * 100, x[q].mean() * 100, S.tweek(x[q], tt[q]), int((X['tail'][idx][q] > 0).sum()),
                     v[q & (X['tail'][idx] > 0)].mean() * 100 if (q & (X['tail'][idx] > 0)).any() else float('nan')))
    q = tt < CUT; print('  ВЕРДИКТ LF на періоді до 11.12.2025: %s' % verdict(v[q], x[q], tt[q]))


if __name__ == '__main__':
    main()
