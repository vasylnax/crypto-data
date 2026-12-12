"""L1P34 (HYPOTHESES.md 12.12.2026): стоп L1 30% проти 34% попарно на тих самих сигналах і чи є «дно» після −30% (винос плеча 3). Спершу lstop6_run.py (кеш сигналів).
ST_SUP=cg3 python3 research/l1p34_run.py"""
import os, sys, pickle, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np
import st_lib as S, lstop6_run as X

if __name__ == '__main__':
    REC = pickle.load(open('/tmp/ws3/lstop6_rec.pkl', 'rb')); n = len(REC); T = np.array([r['t'] for r in REC]); split = int(np.median(T)); ST = (.30, .32, .34, .36, .38, .40)
    P = {s: np.array([X.sim(r, s)[0] for r in REC]) for s in ST}; W = {s: np.array([X.sim(r, s)[2] for r in REC]) for s in ST}
    print('=== Попарно на тих самих %d сигналах, без місць ===' % n)
    for s in ST:
        d = P[s] - P[.30]; print('  стоп %2.0f%%: на сигнал $%+6.1f | стопів %2.0f%%, тейків %2.0f%% | різниця з 30%%: $%+5.1f на сигнал (t по тижнях %+.2f); перша половина $%+5.1f, друга $%+5.1f' % (
            s * 100, P[s].mean(), (W[s] == 'стоп').mean() * 100, (W[s] == 'тейк').mean() * 100, d.mean(), S.tweek(d, T) if s > .30 else 0, d[T < split].mean(), d[T >= split].mean()))
    a = (W[.30] == 'стоп') & (W[.34] != 'стоп'); b = (W[.30] == 'стоп') & (W[.34] == 'стоп')
    print('  вибило при 30%%, але не при 34%%: %d угод (%.0f%% усіх стопів при 30%%) → тейк %d, за часом %d; при 34%% вони дали в середньому $%+.0f замість $%+.0f; у плюсі з них %d' % (
        a.sum(), a.sum() / (W[.30] == 'стоп').sum() * 100, (W[.34][a] == 'тейк').sum(), (W[.34][a] == 'час').sum(), P[.34][a].mean(), P[.30][a].mean(), (P[.34][a] > 0).sum()))
    print('  вибило в обох: %d угод; при 34%% кожна на $%.0f дорожча ($%+.0f проти $%+.0f)' % (b.sum(), (P[.30][b] - P[.34][b]).mean(), P[.34][b].mean(), P[.30][b].mean()))
    print('  рахунок: врятовані дали %+.0f, дорожчі стопи %+.0f, разом %+.0f на %d сигналів' % ((P[.34][a] - P[.30][a]).sum(), (P[.34][b] - P[.30][b]).sum(), (P[.34] - P[.30]).sum(), n))
    # найглибше падіння до тейку +100% або кінця 30 діб
    mae = []; fin = []
    for r in REC:
        e = r['e']; L = r['Ls']; ok = L > 0; mt = ok & (r['Hs'] >= 2 * e); jt = int(mt.argmax()) if mt.any() else len(L) - 1; seg = L[:jt + 1]; seg = seg[seg > 0]
        mae.append(1 - seg.min() / e if len(seg) else 0.0); fin.append((2.0 if mt.any() else r['cend'] / e) - 1)
    mae = np.array(mae); fin = np.array(fin); r30 = mae >= .30
    print('\n=== Чи є «дно» після −30%% ===')
    print('  дійшли до −30%%: %d із %d (%.0f%%)' % (r30.sum(), n, r30.mean() * 100)); prev = r30.sum()
    for d in (.32, .34, .36, .38, .40, .45, .50, .60):
        m = mae >= d; print('    із них пішли далі до −%2.0f%%: %3d (%.0f%% тих, хто дійшов до −30%%; на цьому кроці відсіялось %d)' % (d * 100, m.sum(), m.sum() / r30.sum() * 100, prev - m.sum())); prev = m.sum()
    for lo, hi in ((.26, .30), (.30, .34), (.34, .38), (.38, .45), (.45, 1.0)):
        m = (mae >= lo) & (mae < hi); print('  дно в межах −%2.0f…−%2.0f%%: %3d сигналів | потім дійшли до +100%%: %2d (%.0f%%) | підсумок без стопа: середнє %+5.0f%%, у плюсі %2.0f%%' % (
            lo * 100, min(hi, .99) * 100, m.sum(), (fin[m] >= 1).sum(), (fin[m] >= 1).mean() * 100 if m.any() else 0, fin[m].mean() * 100 if m.any() else 0, (fin[m] > 0).mean() * 100 if m.any() else 0))
