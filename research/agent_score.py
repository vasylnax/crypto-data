"""Щоденний підсумок паперового агента з журналу (гілка bot-log, botlog/agent.jsonl): рішення, витрати й угоди за трейдерами і типами подій, стан критеріїв G1–G4.
Запуск: git fetch origin '+bot-log:refs/remotes/origin/bot-log' && python3 research/agent_score.py [файл]"""
import collections, json, subprocess, sys
import numpy as np


def etype(kind, event):
    e = (event or '').lower()
    if kind == 'news':
        return 'делістинг' if 'делістинг' in e else 'новий лістинг' if 'лістинг' in e else 'оголошення'
    if kind == 'mover':
        return 'памп доби' if e.startswith('памп') else 'обвал доби'
    return {'fast': 'різкий рух', 'liq': 'ліквідації', 'signal': 'сигнал бота', 'recheck': 'повторна перевірка', 'position': 'ведення позиції'}.get(kind, kind or '?')


def ms(x):
    x = np.asarray(x, float); return (len(x), x.mean(), x.std(ddof=1) / np.sqrt(len(x)) if len(x) > 1 else float('nan'), (x > 0).mean() * 100) if len(x) else (0, float('nan'), float('nan'), float('nan'))


def main():
    raw = open(sys.argv[1], encoding='utf-8').read() if len(sys.argv) > 1 else subprocess.check_output(['git', 'show', 'origin/bot-log:botlog/agent.jsonl']).decode()
    R = [json.loads(x) for x in raw.splitlines() if x.strip()]
    if not R:
        print('журнал порожній'); return
    D = [r for r in R if r.get('type') == 'decision']; C = [r for r in R if r.get('type') == 'close']; T = [r for r in R if r.get('type') == 'triage']; S = [r for r in R if r.get('type') == 'stats']
    hours = (R[-1]['t'] - R[0]['t']) / 3600_000
    print('журнал: %d записів за %.1f год | розборів подій %d | рішень %d | закритих угод %d | витрачено $%.2f' % (len(R), hours, len(T), len(D), len(C), sum(r.get('cost', 0) for r in R)))
    day = collections.defaultdict(float)
    for r in R:
        day[__import__('time').strftime('%m-%d', __import__('time').gmtime(r['t'] / 1000))] += r.get('cost', 0)
    print('витрати за добами (UTC):', {k: round(v, 2) for k, v in day.items()})
    print('\nтрейдери:')
    for tr in sorted({r.get('trader') for r in D}):
        Q = [r for r in D if r.get('trader') == tr]; W = [r for r in C if r.get('trader') == tr]; n, m, se, pos = ms([r['pnl_pct'] for r in W])
        act = collections.Counter(r.get('action') for r in Q)
        print('  %-18s рішень %3d: %s | за рішення $%.3f | пошуків на рішення %.1f | угод %d%s' % (tr, len(Q), dict(act), sum(r.get('cost', 0) for r in Q) / len(Q), np.mean([len(r.get('web') or []) for r in Q]), n,
              (': %+.2f%% ± %.2f, плюсових %.0f%%, сума %+.1f%%' % (m, se, pos, sum(r['pnl_pct'] for r in W))) if n else ''))
    print('\nза типами подій (усі трейдери):')
    types = collections.defaultdict(lambda: {'ev': set(), 'dec': 0, 'act': collections.Counter(), 'cost': 0.0, 'pnl': []})
    for r in D:
        t = types[etype(r.get('kind'), r.get('event'))]; t['ev'].add((r.get('s'), r['t'] // 600_000)); t['dec'] += 1; t['act'][r.get('action')] += 1; t['cost'] += r.get('cost', 0)
    for r in C:
        types[etype(r.get('kind'), r.get('event'))]['pnl'].append(r['pnl_pct'])
    for k, t in sorted(types.items(), key=lambda kv: -kv[1]['cost']):
        n, m, se, pos = ms(t['pnl'])
        print('  %-20s подій %3d | рішень %3d %s | $%.2f | угод %d%s' % (k, len(t['ev']), t['dec'], dict(t['act']), t['cost'], n, (': %+.2f%% ± %.2f, плюсових %.0f%%' % (m, se, pos)) if n else ''))
    rep = collections.Counter((r.get('s'), r.get('trader')) for r in D); many = {k[0]: v for k, v in rep.items() if v >= 3}
    if many:
        print('\nодна монета розібрана 3+ разів одним трейдером:', many)
    if S:
        agg = collections.Counter()
        for s in S:
            for k, v in s.items():
                if k.startswith('ev_') or k in ('triaged', 'escalated', 'paced', 'decisions', 'entries') or k.endswith('_err'):
                    agg[k] += v if isinstance(v, (int, float)) else 0
        print('\nсенсор і сортування за %d год: %s' % (len(S), dict(agg)))
    # критерії
    print('\nкритерії (HYPOTHESES.md):')
    for tr in sorted({r.get('trader') for r in C}):
        W = sorted([r for r in C if r.get('trader') == tr], key=lambda r: r['t']); x = np.array([r['pnl_pct'] for r in W]); n, m, se, _ = ms(x)
        cost = sum(r.get('cost', 0) for r in D if r.get('trader') == tr)
        print('  %s: G1 угод %d із 50, середнє %+.2f%% (треба >= +0.5 і >= 1.65 похибки: %s) | G4 ціна API на угоду $%.2f проти прибутку $%.2f на $1000' % (
            tr, n, m, 'так' if n > 1 and m >= 0.5 and m / se >= 1.65 else 'ні', cost / max(n, 1), m * 10))
        hi = [r['pnl_pct'] for r in W if (r.get('confidence') or 0) >= 0.6]; lo = [r['pnl_pct'] for r in W if (r.get('confidence') or 0) < 0.6]
        if hi and lo:
            print('    G3 впевненість >= 0.6: %d угод %+.2f%% | < 0.6: %d угод %+.2f%%' % (len(hi), np.mean(hi), len(lo), np.mean(lo)))
    if not C:
        print('  закритих угод ще немає')


if __name__ == '__main__':
    main()
