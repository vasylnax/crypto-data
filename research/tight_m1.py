"""Сигнали бота v2 на хвилинних свічках (sig_m1.py, гілка bt-sigm1): стоп/тейк за ціною від 8/12 до 1/1.5, з фандингом і витратами. Порівняння в % від застави при плечі, що робить стоп рівним 8% застави."""
import json, os, subprocess, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd, tight_run as TR
R = json.loads(subprocess.check_output(['git', 'show', 'origin/bt-sigm1:res.json'])); S = pd.read_csv(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'replay', 'v2_signals.csv')).set_index(['sym', 't'])
T = pd.read_pickle('/tmp/trades3y.pkl'); YI = {(r.sym, int(r.t)): int(r.yi) for r in T[(T.S1b == 1) & (T.oiusd < 11e6)].itertuples()}
print('сигналів %d, з хвилинними даними %d, лімітка налилась у %d' % (len(S), len(R), sum(1 for x in R if x['fill'] is not None)))
F = [x for x in R if x['fill'] is not None]; hourly_filled = int((S.loc[[(x['sym'], x['t']) for x in R]].delay <= 6).sum()); print('за годинною моделлю серед них налилось би %d' % hourly_filled)
T0 = 495240
print('стоп/тейк за ціною | плече | на угоду від позиції, витрати 0.1%% | витрати 0.25%% + 0.3%% на стопі (± похибка) | у %% від застави | плюсових | стоп/тейк/час | годин | до 07.2026 / після')
for v in ('8/12', '4/6', '3/4.5', '2/3', '1.6/2.4', '1/1.5'):
    a = []; b = []; why = {'s': 0, 't': 0, 'h': 0}; hrs = []; new = []
    for x in F:
        p, mins, w = x['v'][v]; H = TR.hy(x['sym'], YI[(x['sym'], x['t'])]); h0 = x['t'] + 1 + x['fill'] // 60; h1 = x['t'] + 1 + (x['fill'] + mins) // 60
        f = float(H.fr[(H.index > h0) & (H.index <= h1)].sum()); a.append(p + f - 0.001); b.append(p + f - 0.0025 - (0.003 if w == 's' else 0)); why[w] += 1; hrs.append(mins / 60); new.append(x['t'] >= T0)
    a, b, new = np.array(a), np.array(b), np.array(new); sl = float(v.split('/')[0]) / 100; lev = 0.08 / sl; se = b.std() / np.sqrt(len(b))
    print('  %-8s x%-4.1f  %+.2f%%   |  %+.2f%% ± %.2f  |  %+.2f%% ± %.2f  | %2.0f%% | %d/%d/%d | %.1f | %+.2f%% / %+.2f%%' % (v, lev, a.mean() * 100, b.mean() * 100, se * 100, b.mean() * 100 * lev, se * 100 * lev, (b > 0).mean() * 100, why['s'], why['t'], why['h'], np.mean(hrs), b[~new].mean() * 100 * lev, b[new].mean() * 100 * lev))
