"""Набори анонімних досьє для масового повтору через API (agent.py replay <набір>).
  s1b      — сигнали бота за правилами v2 (S1b, OI < $11 млн) після 01.07.2026: годинне досьє на момент сигналу;
  collapse — обвали парабол E1 з хвилинними даними (ті самі досьє, що в сліпому повторі).
У наборі лише текст досьє: без назви монети, без дати, без результату. Ключ (монета, година, результат) лежить окремо в research/replay/."""
import sys, os, gzip, json, random; sys.path.insert(0, 'research')
import numpy as np, pandas as pd, replay_prep as P, warnings; warnings.filterwarnings('ignore')
OUT = 'agent/sets'; KEY = 'research/replay'; os.makedirs(OUT, exist_ok=True)


def s1b_dossier(r):
    """Усе, що було відомо на момент сигналу (закриття години t). Ціни в індексі: 100 = ціна сигналу."""
    H = P.hourly(r.sym); Hp = H[H.index <= r.t]; B = P.hourly('BTCUSDT'); Bp = B[B.index <= r.t]
    P0 = float(Hp.c.iloc[-1]); ix = lambda p: p / P0 * 100; d1 = Hp.iloc[-24:]; d14 = Hp.iloc[-336:]; d90 = Hp.iloc[-2160:]
    L = ['ПОДІЯ: сигнал бота S1b — фандинг %+.3f%%, OI за добу %+.0f%%, ціна за добу %+.1f%%, OI $%.1f млн. Бот ставить лімітку на шорт на 2%% вище поточної ціни.' % (
        r.f, r.oi24 * 100, r.r24 * 100, r.oiusd / 1e6),
        'ЧАС: %02d:00 UTC (дата прихована). Ціни в індексі: 100 = поточна ціна.' % ((r.t + 1) % 24),
        'МОНЕТА (назва прихована) | за 24 год макс %.1f, мін %.1f | обсяг за добу $%.1f млн | за 14 днів: мін %.1f, макс %.1f | за 90 днів: мін %.1f, макс %.1f | історія в даних %d дн. | спот на Binance: %s' % (
            ix(d1.h.max()), ix(d1.l.min()), d1.qv.sum() / 1e6, ix(d14.l.min()), ix(d14.h.max()), ix(d90.l.min()), ix(d90.h.max()), len(Hp) // 24,
            ('є, його частка в обсязі %.0f%%' % (r.spot_share * 100)) if r.hasspot == 1 and np.isfinite(r.spot_share) else 'немає')]
    pay = Hp.fr[Hp.fr != 0].iloc[-8:]
    if len(pay):
        gaps = np.diff(pay.index.values); iv = int(np.median(gaps)) if len(gaps) else 8
        L.append('ФАНДИНГ: остання відома ставка %+.3f%%; останні виплати, %%: %s (інтервал %d год, остання %d год тому)' % (
            float(Hp.flast.iloc[-1]) * 100, ' '.join('%+.3f' % (x * 100) for x in pay.values), iv, r.t + 1 - int(pay.index[-1])))
    q = Hp.iloc[-36:]
    L.append('OI, $ млн (щогодини, старі→нові): ' + ' '.join('%.2f' % (x / 1e6) for x in (q.oi * q.c).values))
    L.append('НАТОВП лонг/шорт за акаунтами (щогодини): ' + ' '.join('%.2f' % x for x in q.crowd.values))
    L.append('ТОП-ТРЕЙДЕРИ лонг/шорт за позиціями (щогодини): ' + ' '.join('%.2f' % x for x in q.toppos.values))
    if r.hasspot == 1 and np.isfinite(r.basis):
        L.append("СПОТ: ф'ючерс до споту %+.2f%%; чисті ринкові купівлі за 24 год: спот %+.1f%% обсягу, ф'ючерс %+.1f%% обсягу" % (r.basis * 100, r.snet24 * 100, r.fnet24 * 100))
    else:
        L.append("ПОТІК: чисті ринкові купівлі на ф'ючерсі за 24 год %+.1f%% обсягу" % (r.fnet24 * 100))
    if len(Bp) > 170:
        L.append('РИНОК: BTC за годину %+.2f%%, за 24 год %+.2f%%, за 7 днів %+.1f%%; частка монет у плюсі за добу %.0f%%; сигналів бота цієї години по всіх монетах: %d, за добу: %d' % (
            (Bp.c.iloc[-1] / Bp.c.iloc[-2] - 1) * 100, (Bp.c.iloc[-1] / Bp.c.iloc[-25] - 1) * 100, (Bp.c.iloc[-1] / Bp.c.iloc[-169] - 1) * 100, r.breadth * 100, r.nsig_h, r.nsig24))
    D = Hp.copy(); D['d'] = D.index // 24; G = D.groupby('d').agg(o=('o', 'first'), c=('c', 'last'), qv=('qv', 'sum')).iloc[-22:-1]
    L.append('ДНІ (закриття, зміна %, обсяг $ млн), старі→нові, без сьогоднішнього: ' + ' | '.join('%.0f %+.0f %.0f' % (ix(x.c), (x.c / x.o - 1) * 100, x.qv / 1e6) for x in G.itertuples()))
    hh = Hp.iloc[-48:]
    L.append('ГОДИНИ (година UTC, закриття, макс, мін, обсяг $ млн, перевага купівель $ тис.): ' + ' | '.join(
        '%02d %.1f %.1f %.1f %.2f %+.0f' % (int(i) % 24, ix(x.c), ix(x.h), ix(x.l), x.qv / 1e6, x.fnet / 1e3) for i, x in zip(hh.index, hh.itertuples())))
    return '\n'.join(L)


def main():
    rnd = random.Random(20261209)
    T = pd.read_pickle('/tmp/trades3y.pkl'); V = T[(T.S1b) & (T.oiusd < 11e6) & (T.yi == 2) & (T.t >= P.T_FROM)].copy()
    V = V.sample(frac=1, random_state=20261209).reset_index(drop=True); key = {}; n = 0
    with gzip.open(OUT + '/s1b.jsonl.gz', 'wt', encoding='utf-8') as f:
        for r in V.itertuples():
            try:
                txt = s1b_dossier(r)
            except Exception as e:  # noqa: BLE001
                print('пропуск', r.sym, type(e).__name__, str(e)[:60]); continue
            n += 1; i = 's%04d' % n; key[i] = {'sym': r.sym, 't': int(r.t), 'p': round(float(r.p), 5), 'delay': int(r.delay), 'hold': int(r.hold)}
            f.write(json.dumps({'id': i, 'set': 's1b', 'text': txt}, ensure_ascii=False) + '\n')
    json.dump(key, open(KEY + '/s1b.key.json', 'w')); P0 = np.array([v['p'] for v in key.values()])
    print('s1b: %d сигналів, середній результат бота %+.2f%% ± %.2f, плюсових %.0f%%' % (n, P0.mean() * 100, P0.std() / np.sqrt(n) * 100, (P0 > 0).mean() * 100))
    EV = pd.read_pickle('/tmp/collapse.pkl'); EV = EV[(EV.rule == 'E1') & (EV.sym != 'EVAAUSDT')]; ev = [(r.sym, int(r.t), float(r.mult)) for r in EV.itertuples()]
    rnd.shuffle(ev); ev.sort(key=lambda x: x[1] < P.T_FROM); key = {}; n = 0          # спершу події після 01.07.2026 (поза навчанням моделі)
    with gzip.open(OUT + '/collapse.jsonl.gz', 'wt', encoding='utf-8') as f:
        for sym, t, mult in ev:
            if not (os.path.exists('%s/%s_%d.json.gz' % (P.M1, sym, t)) and os.path.exists('%s/%s_%d.json.gz' % (P.M5, sym, t))) or t < P.hourly('BTCUSDT').index[0] + 400:
                continue
            M = (t + 1) * 60
            try:
                K, Q = P.load(sym, t)
                if M + 1500 > K.index[-1] or K[K.index < M].qv.iloc[-1440:].sum() < 3e6 or Q[Q.index <= M - 1].crowd.notna().sum() < 100:
                    continue
                txt = P.dossier(sym, t, M, 'обвал після параболи: годинна свічка закрилась на -25%% або нижче від максимуму (%.1fx за 14 днів)' % mult)
            except Exception:  # noqa: BLE001
                continue
            n += 1; i = 'c%04d' % n; key[i] = {'sym': sym, 't': t, 'M': M, 'clean': bool(t >= P.T_FROM)}
            f.write(json.dumps({'id': i, 'set': 'collapse', 'text': txt}, ensure_ascii=False) + '\n')
    json.dump(key, open(KEY + '/collapse.key.json', 'w')); print('collapse: %d подій, із них після 01.07.2026: %d' % (n, sum(v['clean'] for v in key.values())))


_HA = {}


def hourly_all(sym):
    """Годинні дані монети за всі три роки одним рядом (файли років перекриваються на місяць)."""
    if sym not in _HA:
        fs = [P.L.load('%s/%s.npz' % (d, sym)) for d in ('/tmp/bth_y3', '/tmp/bth_y2', '/tmp/bth_local') if os.path.exists('%s/%s.npz' % (d, sym))]
        D = pd.concat(fs); _HA[sym] = D[~D.index.duplicated(keep='last')].sort_index()
    return _HA[sym]


def old():
    """s1b_old — усі сигнали v2 до 01.07.2026 (перевірка V1 з HYPOTHESES.md). Ті самі досьє; порядок випадковий, щоб обірваний прогін лишався випадковою вибіркою."""
    P.hourly = hourly_all
    T = pd.read_pickle('/tmp/trades3y.pkl'); V = T[(T.S1b) & (T.oiusd < 11e6) & (T.t < P.T_FROM)].copy()
    V = V.sample(frac=1, random_state=20261210).reset_index(drop=True); key = {}; n = 0
    with gzip.open(OUT + '/s1b_old.jsonl.gz', 'wt', encoding='utf-8') as f:
        for r in V.itertuples():
            try:
                txt = s1b_dossier(r)
            except Exception as e:  # noqa: BLE001
                print('пропуск', r.sym, type(e).__name__, str(e)[:60]); continue
            n += 1; i = 'o%04d' % n; key[i] = {'sym': r.sym, 't': int(r.t), 'p': round(float(r.p), 5), 'delay': int(r.delay), 'hold': int(r.hold), 'yi': int(r.yi)}
            f.write(json.dumps({'id': i, 'set': 's1b', 'text': txt}, ensure_ascii=False) + '\n')
    json.dump(key, open(KEY + '/s1b_old.key.json', 'w')); P0 = np.array([v['p'] for v in key.values()])
    print('s1b_old: %d сигналів, середній результат бота %+.2f%% ± %.2f, плюсових %.0f%%' % (n, P0.mean() * 100, P0.std() / np.sqrt(n) * 100, (P0 > 0).mean() * 100))


if __name__ == '__main__':
    old() if sys.argv[1:] == ['old'] else main()
