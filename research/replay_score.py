"""Оцінка сліпого повтору: рішення з /tmp/replay/decisions.json проти того, що сталося. Рушій як у агента:
вхід за ціною відкриття через 2 хв після останньої видимої свічки, витрати 0.25%, +0.3% на стопі, стоп раніше за тейк, фандинг."""
import sys, json; sys.path.insert(0, 'research')
import numpy as np, pandas as pd, replay_prep as P
COST, SLIP = 0.0025, 0.003


def trade(sym, t, M, side, stop, tp, hold):
    K, _ = P.load(sym, t); k = K[K.index >= M + 2]; e = float(k.o.iloc[0]); t0 = int(k.index[0]); fr = P.hourly(sym).fr
    for m, r in zip(k.index, k.itertuples()):
        if m - t0 >= hold:
            g, why = side * (r.o / e - 1), 'час'; break
        adv = (r.h / e - 1) if side < 0 else (1 - r.l / e); fav = (1 - r.l / e) if side < 0 else (r.h / e - 1)
        if adv * 100 >= stop:
            g, why = -max(stop / 100, -side * (r.o / e - 1)) - SLIP, 'стоп'; break
        if fav * 100 >= tp:
            g, why = tp / 100, 'тейк'; break
    else:
        g, why, m = side * (float(k.c.iloc[-1]) / e - 1), 'кінець даних', int(k.index[-1])
    end = int(m) + (0 if why == 'час' else 1)
    f = sum(-side * float(fr.get(H, 0.0)) for H in range(t0 // 60 + 1, end // 60 + 1))
    return {'pnl': (g - COST + f) * 100, 'why': why, 'mins': int(m - t0), 'fund': f * 100, 'gross': g * 100}


def main():
    meta = json.load(open('/tmp/replay/meta.json')); dec = json.load(open('/tmp/replay/decisions.json')); rows = []; base = []; shadow = []
    for k in sorted(meta):
        mt = meta[k]; d = dec[k]; fin = d.get('r2') or d; M = mt['M2'] if d.get('r2') else mt['M']
        act = fin['action']
        if act in ('short', 'long'):
            r = trade(mt['sym'], mt['t'], M, -1 if act == 'short' else 1, fin['stop_pct'], fin['tp_pct'], fin['max_hold_min'])
            rows.append(dict(r, id=k, side=act, conf=fin['confidence'], rnd=2 if d.get('r2') else 1, stop=fin['stop_pct'], tp=fin['tp_pct'], hold=fin['max_hold_min']))
        if fin.get('shadow'):
            s = fin['shadow']; shadow.append(dict(trade(mt['sym'], mt['t'], M, -1, s['stop_pct'], s['tp_pct'], s['max_hold_min']), id=k))
        b = {'id': k, 'traded': act in ('short', 'long'), 'first': dec[k]['action']}
        for nm, sd, st, tp, hd in (('S24', -1, 8, 12, 1440), ('S60', -1, 8, 6, 60), ('L24', 1, 8, 12, 1440), ('L60', 1, 8, 6, 60), ('S4', -1, 8, 12, 240)):
            b[nm] = trade(mt['sym'], mt['t'], mt['M'], sd, st, tp, hd)['pnl']
        base.append(b)
    R = pd.DataFrame(rows); B = pd.DataFrame(base).set_index('id')
    pd.set_option('display.width', 200)
    print(R[['id', 'rnd', 'side', 'conf', 'stop', 'tp', 'hold', 'pnl', 'why', 'mins', 'fund']].round(2).to_string(index=False))
    n = len(R); se = R.pnl.std() / np.sqrt(n)
    print('\nМОЇ УГОДИ: %d | середнє %+.2f%% ± %.2f | медіана %+.2f%% | плюсових %d з %d | сума %+.1f%% | без двох найкращих сума %+.1f%%' % (
        n, R.pnl.mean(), se, R.pnl.median(), (R.pnl > 0).sum(), n, R.pnl.sum(), R.pnl.sort_values().iloc[:-2].sum()))
    print('  перше коло: %d угод, середнє %+.2f%% | друге коло (після повторної перевірки): %d угод, середнє %+.2f%%' % (
        (R.rnd == 1).sum(), R.pnl[R.rnd == 1].mean(), (R.rnd == 2).sum(), R.pnl[R.rnd == 2].mean()))
    print('  виходи: ' + ', '.join('%s %d (%+.2f%%)' % (w, len(g), g.pnl.mean()) for w, g in R.groupby('why')))
    hi = R[R.conf >= 0.56]; lo = R[R.conf < 0.56]
    print('  впевненість >= 0.56: %d угод, середнє %+.2f%% | нижча: %d угод, середнє %+.2f%%' % (len(hi), hi.pnl.mean(), len(lo), lo.pnl.mean()))
    tr = B[B.traded]; sk = B[~B.traded]; names = {'S24': 'шорт 8/12/24 год', 'S4': 'шорт 8/12/4 год', 'S60': 'шорт стоп 8/тейк 6/60 хв', 'L24': 'лонг 8/12/24 год', 'L60': 'лонг стоп 8/тейк 6/60 хв'}
    print('\nМЕХАНІЧНІ ПРАВИЛА з моменту першого погляду (усі 40 подій | де я зайшов, %d | де пропустив, %d):' % (len(tr), len(sk)))
    for c, nm in names.items():
        print('  %-26s %+.2f%% | %+.2f%% | %+.2f%%' % (nm, B[c].mean(), tr[c].mean(), sk[c].mean()))
    if shadow:
        print('\nТІНЬОВІ (не зайшов через надто широкий стоп): ' + '; '.join('%s: %+.1f%% (%s, %d хв)' % (s['id'], s['pnl'], s['why'], s['mins']) for s in shadow))
    R.to_json('/tmp/replay/result.json', orient='records', force_ascii=False); B.to_json('/tmp/replay/base.json', orient='index')


if __name__ == '__main__':
    main()
