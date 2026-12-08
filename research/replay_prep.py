"""Сліпий повтор: анонімні досьє історичних обвалів «станом на хвилину рішення» (без назви монети, без дати, без майбутнього).
python3 research/replay_prep.py make 40      — вибірка й досьє першого кола в /tmp/replay
python3 research/replay_prep.py again       — досьє другого кола для подій, де в decisions.json стоїть recheck_min
Майбутні дані в досьє не потрапляють за побудовою: береться лише те, що закрилось до хвилини рішення."""
import sys, os, gzip, json, random, time; sys.path.insert(0, 'research')
import bth_lib as L, numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
M1 = open('/tmp/m1dir.txt').read().strip(); M5 = open('/tmp/m5dir.txt').read().strip(); OUT = '/tmp/replay'; os.makedirs(OUT, exist_ok=True)
T_FROM = int(time.mktime((2026, 7, 1, 0, 0, 0, 0, 0, 0)) - time.timezone) // 3600; SEED = 20261209
_H = {}


def hourly(sym):
    if sym not in _H:
        _H[sym] = L.load('/tmp/bth_local/%s.npz' % sym)
    return _H[sym]


def load(sym, t):
    K = pd.DataFrame(json.load(gzip.open('%s/%s_%d.json.gz' % (M1, sym, t)))['k'], columns=['m', 'o', 'h', 'l', 'c', 'qv', 'tb']).drop_duplicates('m').set_index('m').sort_index()
    K = K.reindex(range(K.index[0], K.index[-1] + 1)); K['c'] = K.c.ffill()
    for x in ('o', 'h', 'l'):
        K[x] = K[x].fillna(K.c)
    K[['qv', 'tb']] = K[['qv', 'tb']].fillna(0)
    Q = pd.DataFrame(json.load(gzip.open('%s/%s_%d.json.gz' % (M5, sym, t)))['k'], columns=['m', 'oi', 'topacc', 'toppos', 'crowd', 'taker']).drop_duplicates('m').set_index('m').sort_index()
    return K, Q


def hm(m):
    return '%02d:%02d' % ((m // 60) % 24, m % 60)


def dossier(sym, t, M, note):
    """Усе, що було відомо на початок хвилини M (остання закрита хвилинна свічка — M-1). Ціни в індексі: 100 = закриття свічки M-1."""
    K, Q = load(sym, t); Kp = K[K.index < M]; Qp = Q[Q.index <= M - 1].dropna(subset=['oi'])
    P0 = float(Kp.c.iloc[-1]); ix = lambda p: p / P0 * 100
    H = hourly(sym); Hp = H[H.index < M // 60]; B = hourly('BTCUSDT'); Bp = B[B.index < M // 60]
    d1 = Kp.iloc[-1440:]; hi24, lo24 = d1.h.max(), d1.l.min(); qv24 = d1.qv.sum()
    hi14 = Hp.h.iloc[-336:].max(); lo14 = Hp.l.iloc[-336:].min(); h_since = int(len(Hp) - 1 - np.argmax(Hp.h.values[-336:]) - max(0, len(Hp) - 336))
    L_ = ['ПОДІЯ: %s' % note, 'ЧАС: %s UTC (дата прихована). Ціни в індексі: 100 = поточна ціна.' % hm(M),
          'МОНЕТА (назва прихована) | за 24 год %+.1f%% (макс %.1f, мін %.1f) | обсяг за добу $%.1f млн | за 14 днів: мін %.1f, макс %.1f (%.1fx), максимум був %d год тому | історія в даних %d дн.' % (
              (P0 / float(Kp.c.iloc[-1441]) - 1) * 100 if len(Kp) > 1441 else float('nan'), ix(hi24), ix(lo24), qv24 / 1e6, ix(lo14), ix(hi14), hi14 / lo14, h_since, len(Hp) // 24)]
    pay = Hp.fr[Hp.fr != 0].iloc[-6:]
    if len(pay):
        gaps = np.diff(pay.index.values); iv = int(np.median(gaps)) if len(gaps) else 8
        L_.append('ФАНДИНГ: останні виплати, %%: %s (інтервал %d год, остання %d год тому)' % (' '.join('%+.3f' % (x * 100) for x in pay.values), iv, M // 60 - int(pay.index[-1])))
    if len(Qp) >= 6:
        q = Qp.iloc[-18:]; oiusd = q.oi * Kp.c.reindex(q.index, method='ffill')
        L_.append('OI, $ млн (5 хв, старі→нові): ' + ' '.join('%.2f' % (x / 1e6) for x in oiusd.values))
        L_.append('НАТОВП лонг/шорт за акаунтами: ' + ' '.join('%.2f' % x for x in q.crowd.values))
        L_.append('ТОП-ТРЕЙДЕРИ лонг/шорт за позиціями: ' + ' '.join('%.2f' % x for x in q.toppos.values))
        L_.append('ТЕЙКЕРИ купівля/продаж: ' + ' '.join('%.2f' % x for x in q.taker.values))
        if len(Qp) > 290:
            o24 = Qp.oi.iloc[-289] * float(Kp.c.reindex([Qp.index[-289]], method='ffill').iloc[0])
            L_.append('OI добу тому: $%.2f млн; натовп добу тому %.2f; топ-трейдери добу тому %.2f' % (o24 / 1e6, Qp.crowd.iloc[-289], Qp.toppos.iloc[-289]))
    if len(Bp) > 25:
        L_.append('BTC: за годину %+.2f%%, за 24 год %+.2f%%' % ((Bp.c.iloc[-1] / Bp.c.iloc[-2] - 1) * 100, (Bp.c.iloc[-1] / Bp.c.iloc[-25] - 1) * 100))
    D = Hp.copy(); D['d'] = D.index // 24; G = D.groupby('d').agg(o=('o', 'first'), c=('c', 'last'), qv=('qv', 'sum')).iloc[-15:-1]
    L_.append('ДНІ (закриття, зміна %, обсяг $ млн), старі→нові, без сьогоднішнього: ' + ' | '.join('%.0f %+.0f %.0f' % (ix(r.c), (r.c / r.o - 1) * 100, r.qv / 1e6) for r in G.itertuples()))
    hh = Hp.iloc[-24:]
    L_.append('ГОДИНИ (година UTC, закриття, зміна %, обсяг $ млн): ' + ' | '.join('%02d %.1f %+.1f %.1f' % (int(i) % 24, ix(r.c), (r.c / r.o - 1) * 100, r.qv / 1e6) for i, r in zip(hh.index, hh.itertuples())))
    k5 = Kp.copy(); k5['g'] = k5.index // 5; k5 = k5[k5.g < M // 5].groupby('g').agg(o=('o', 'first'), h=('h', 'max'), l=('l', 'min'), c=('c', 'last'), qv=('qv', 'sum'), tb=('tb', 'sum')).iloc[-18:]
    L_.append('СВІЧКИ 5 хв (час, відкр, макс, мін, закр, обсяг $ тис., перевага купівель $ тис.): ' + ' | '.join(
        '%s %.1f %.1f %.1f %.1f %.0f %+.0f' % (hm(int(g) * 5), ix(r.o), ix(r.h), ix(r.l), ix(r.c), r.qv / 1e3, (2 * r.tb - r.qv) / 1e3) for g, r in zip(k5.index, k5.itertuples())))
    k1 = Kp.iloc[-20:]
    L_.append('СВІЧКИ 1 хв (хвилина, макс, мін, закр, обсяг $ тис., перевага купівель $ тис.): ' + ' | '.join(
        '%02d %.2f %.2f %.2f %.0f %+.0f' % (int(m) % 60, ix(r.h), ix(r.l), ix(r.c), r.qv / 1e3, (2 * r.tb - r.qv) / 1e3) for m, r in zip(k1.index, k1.itertuples())))
    return '\n'.join(L_)


def main():
    mode = sys.argv[1]
    if mode == 'make':
        n = int(sys.argv[2]); EV = pd.read_pickle('/tmp/collapse.pkl'); EV = EV[(EV.rule == 'E1') & (EV.yi == 2) & (EV.t >= T_FROM) & (EV.sym != 'EVAAUSDT')]
        ok = [(r.sym, int(r.t), float(r.mult)) for r in EV.itertuples() if os.path.exists('%s/%s_%d.json.gz' % (M1, r.sym, r.t)) and os.path.exists('%s/%s_%d.json.gz' % (M5, r.sym, r.t))]
        random.Random(SEED).shuffle(ok); meta = {}; made = 0
        for sym, t, mult in ok:
            if made >= n:
                break
            M = (t + 1) * 60
            try:
                K, Q = load(sym, t)
                if M + 1500 > K.index[-1] or K[K.index < M].qv.iloc[-1440:].sum() < 3e6 or Q[Q.index <= M - 1].crowd.notna().sum() < 100:
                    continue
                txt = dossier(sym, t, M, 'обвал після параболи: годинна свічка закрилась на -25%% або нижче від максимуму (%.1fx за 14 днів)' % mult)
            except Exception as e:  # noqa: BLE001
                print('пропуск', type(e).__name__, str(e)[:80]); continue
            made += 1; meta['%02d' % made] = {'sym': sym, 't': t, 'M': M}
            open('%s/d_%02d.txt' % (OUT, made), 'w').write('=== ПОДІЯ %02d ===\n%s\n' % (made, txt))
        json.dump(meta, open(OUT + '/meta.json', 'w')); print('підходящих подій: %d, зроблено досьє: %d' % (len(ok), made))
    elif mode == 'again':
        meta = json.load(open(OUT + '/meta.json')); dec = json.load(open(OUT + '/decisions.json')); n = 0
        for k, d in sorted(dec.items()):
            if d.get('recheck_min') and d.get('action') == 'skip' and 'M2' not in meta[k]:
                M2 = meta[k]['M'] + int(d['recheck_min']); meta[k]['M2'] = M2; n += 1
                open('%s/r_%s.txt' % (OUT, k), 'w').write('=== ПОДІЯ %s, повторна перевірка через %d хв ===\n%s\n' % (
                    k, d['recheck_min'], dossier(meta[k]['sym'], meta[k]['t'], M2, 'повторна перевірка на твоє прохання (перше рішення: skip — %s)' % d.get('reason', '')[:160])))
        json.dump(meta, open(OUT + '/meta.json', 'w')); print('досьє другого кола:', n)


if __name__ == '__main__':
    main()
