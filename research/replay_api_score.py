"""Оцінка тренажера (agent.py replay) за ключем: python3 research/replay_api_score.py s1b|collapse [файл результатів]
Без другого аргументу бере botlog/replay_<набір>.jsonl із гілки bot-log (спершу: git fetch origin '+refs/heads/bot-log:refs/remotes/origin/bot-log')."""
import sys, json, subprocess; sys.path.insert(0, 'research')
import numpy as np, pandas as pd
name = sys.argv[1]
raw = open(sys.argv[2], encoding='utf-8').read() if len(sys.argv) > 2 else subprocess.check_output(['git', 'show', 'origin/bot-log:botlog/replay_%s.jsonl' % name]).decode()
R = pd.DataFrame([json.loads(x) for x in raw.splitlines() if x.strip()]); key = json.load(open('research/replay/%s.key.json' % name))
se = lambda x: x.std() / np.sqrt(len(x)) if len(x) > 1 else float('nan')
print('набір %s: рішень %d, моделі %s, витрачено $%.2f' % (name, len(R), R.model.value_counts().to_dict(), R.cost.sum()))
if name.startswith('s1b'):
    R['p'] = R.id.map(lambda i: key[i]['p'] * 100); R['tk'] = R['take'].astype(bool)
    for m, G in R.groupby('model'):
        T, S = G[G.tk], G[~G.tk]; d = T.p.mean() - S.p.mean() if len(S) and len(T) else float('nan'); sd = np.sqrt(se(T.p) ** 2 + se(S.p) ** 2) if len(S) > 1 and len(T) > 1 else float('nan')
        print('\n%s: сигналів %d, усі разом %+.2f%% ± %.2f' % (m, len(G), G.p.mean(), se(G.p)))
        print('  взяв %d (%.0f%%): %+.2f%% ± %.2f, плюсових %.0f%% | пропустив %d: %+.2f%% ± %.2f | різниця %+.2f в.п. ± %.2f (t = %.1f)' % (
            len(T), len(T) / len(G) * 100, T.p.mean(), se(T.p), (T.p > 0).mean() * 100, len(S), S.p.mean() if len(S) else float('nan'), se(S.p), d, sd, d / sd if sd == sd and sd > 0 else float('nan')))
        for lo, hi in ((0, .45), (.45, .55), (.55, .65), (.65, 1.01)):
            Q = G[(G.confidence >= lo) & (G.confidence < hi)]
            if len(Q):
                print('  впевненість %.2f–%.2f: %3d сигналів, середнє %+.2f%%, плюсових %.0f%%' % (lo, min(hi, 1), len(Q), Q.p.mean(), (Q.p > 0).mean() * 100))
        print('  зв\'язок впевненості з результатом (кореляція рангів): %+.3f' % G.confidence.rank().corr(G.p.rank()))
    if name == 's1b_old':                                                # перевірка V1 з HYPOTHESES.md
        for m, G in R.groupby('model'):
            a, b = G[G.tk].p, G[~G.tk].p; d = a.mean() - b.mean() if len(b) > 1 else float('nan'); e = (se(a) ** 2 + se(b) ** 2) ** 0.5 if len(b) > 1 else float('nan')
            ok = len(b) >= 20 and d >= 3 and d / e >= 2
            print('\nV1 для %s: відмов %d (треба ≥ 20), різниця %+.2f в.п. (треба ≥ 3), t = %.1f (треба ≥ 2) → %s' % (m, len(b), d, d / e, 'ПРОЙДЕНО' if ok else 'не пройдено'))
            G = G.assign(yi=G.id.map(lambda i: key[i].get('yi')))
            for y, Q in G.groupby('yi'):
                print('  рік %s: взяв %d (%+.2f%%), пропустив %d (%s)' % (('2023-24', '2024-25', '2025-26')[int(y)], Q.tk.sum(), Q[Q.tk].p.mean(), (~Q.tk).sum(), '%+.2f%%' % Q[~Q.tk].p.mean() if (~Q.tk).sum() else '—'))
    W = R.pivot_table(index='id', columns='model', values='tk', aggfunc='first').dropna().astype(bool)
    import itertools
    pp = pd.Series({i: key[i]['p'] * 100 for i in W.index})
    for a, b in itertools.combinations(W.columns, 2):
        print('\nзгода %s і %s: %.0f%% (обидві взяли %d, обидві пропустили %d, розійшлись %d)' % (a, b, (W[a] == W[b]).mean() * 100, (W[a] & W[b]).sum(), (~W[a] & ~W[b]).sum(), (W[a] != W[b]).sum()))
        for nm, mask in (('обидві взяли', W[a] & W[b]), ('обидві пропустили', ~W[a] & ~W[b]), ('розійшлись', W[a] != W[b])):
            if mask.sum():
                print('  %s: %d, результат бота %+.2f%% ± %.2f' % (nm, mask.sum(), pp[mask].mean(), se(pp[mask])))
else:
    import replay_score as S                                           # той самий рушій, що в сліпому повторі
    rows = []
    for r in R.itertuples():
        k = key[r.id]; b = S.trade(k['sym'], k['t'], k['M'], -1, 8, 12, 240)['pnl']
        if r.action in ('short', 'long'):
            x = S.trade(k['sym'], k['t'], k['M'], -1 if r.action == 'short' else 1, r.stop_pct, r.tp_pct, int(r.max_hold_min))
            rows.append({'model': r.model, 'id': r.id, 'clean': k['clean'], 'side': r.action, 'conf': r.confidence, 'pnl': x['pnl'], 'why': x['why'], 'base': b})
        else:
            rows.append({'model': r.model, 'id': r.id, 'clean': k['clean'], 'side': 'skip', 'conf': r.confidence, 'pnl': np.nan, 'why': '', 'base': b})
    X = pd.DataFrame(rows)
    for m, G in X.groupby('model'):
        T = G[G.side != 'skip']
        print('\n%s: подій %d, угод %d (шортів %d, лонгів %d): середнє %+.2f%% ± %.2f, плюсових %.0f%%, без двох найкращих сума %+.1f%%' % (
            m, len(G), len(T), (T.side == 'short').sum(), (T.side == 'long').sum(), T.pnl.mean(), se(T.pnl), (T.pnl > 0).mean() * 100, T.pnl.sort_values().iloc[:-2].sum() if len(T) > 2 else float('nan')))
        print('  механічний шорт 8/12/4 год: на вибраних подіях %+.2f%%, на пропущених %+.2f%%; парна різниця %+.2f в.п. ± %.2f' % (
            T.base.mean(), G[G.side == 'skip'].base.mean(), (T.pnl - T.base).mean(), se(T.pnl - T.base)))
        for nm, Q in (('події після 01.07.2026', T[T.clean]), ('раніші', T[~T.clean]), ('впевненість >= 0.6', T[T.conf >= 0.6]), ('впевненість < 0.6', T[T.conf < 0.6])):
            if len(Q):
                print('  %s: %d угод, середнє %+.2f%% ± %.2f' % (nm, len(Q), Q.pnl.mean(), se(Q.pnl)))
