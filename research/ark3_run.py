"""AK3: під час пампу монети виводили з бірж, потім потік розвернувся на приплив → шорт. Постановка — HYPOTHESES.md (09.12.2026). Дані: bt-ark flows.json.gz (уже зібрані)."""
import os, re, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd, crowd_run as C, ark_run as A


def main():
    T = A.load()['tokens']; ev = {k: [] for k in ('A', 'B', 'cA', 'cB')}; names = []; used = 0
    for sym, tok in T.items():
        if sym in ('MYXUSDT', 'EVAAUSDT'):
            continue
        try:
            D = C.series(sym)
        except Exception:  # noqa: BLE001
            continue
        mult = float(re.match(r'^(1000000|10000|1000)?', sym).group(1) or 1); pa = tok.get('price') or 0; pf = float(D.c.iloc[-1]) / mult
        if not pa or not (0.4 <= pa / pf <= 2.5):
            continue
        days, fin, fout = A.daily(tok)
        if len(days) < 40:
            continue
        used += 1; net = fin - fout; idx = D.index.values; c, l, qv = D.c.values, D.l.values, D.qv.values; pos = {int(h): i for i, h in enumerate(idx)}; last = {'e': -99, 'c': -99}
        for j in range(20, len(days)):
            d = int(days[j]); i = pos.get((d + 1) * 24)
            if i is None or i < 14 * 24 or i + 2 >= len(c) or days[j] - days[j - 5] != 5:
                continue
            if np.nansum(qv[i - 24:i]) < 5e6 or not c[i - 1] >= 2 * np.nanmin(l[i - 14 * 24:i]):
                continue
            t = int(idx[i]); w = net[j - 5:j]
            if d - last['c'] >= 14:
                last['c'] = d; ev['cA'].append((C.short(D, i, 0.15, 0.30, 168)[0], t)); ev['cB'].append((C.short(D, i, 0.08, 0.12, 72)[0], t))
            if (w < 0).sum() >= 3 and w.sum() <= -1e6 and net[j] >= 5e5 and d - last['e'] >= 14:
                last['e'] = d; a = C.short(D, i, 0.15, 0.30, 168)[0]; ev['A'].append((a, t)); ev['B'].append((C.short(D, i, 0.08, 0.12, 72)[0], t))
                names.append((sym, str(pd.Timestamp(d, unit='D').date()), round(w.sum() / 1e6, 1), round(net[j] / 1e6, 1), round(c[i - 1] / np.nanmin(l[i - 14 * 24:i]), 1), round(a * 100, 1)))
    print('монет у розрахунку: %d' % used)
    print('ОСНОВНИЙ ТЕСТ. Зарахування AK3-A: середнє >= +2.0%, t >= 2.5, обидві половини, краще за контроль на >= 2 в.п.; подій >= 30')
    print(C.line('AK3-A памп + розворот потоку: шорт 15/30/7 діб', ev['A'])); print(C.line('контроль: памп без умови про потоки, 15/30/7 діб', ev['cA']))
    print(C.line('AK3-B те саме, 8/12/72 год', ev['B'])); print(C.line('контроль, 8/12/72 год', ev['cB']))
    if names:
        print(pd.DataFrame(names, columns=['монета', 'доба', 'відплив за 5 діб $млн', 'приплив у добу $млн', 'ріст від дна, разів', 'результат %']).to_string(index=False))


if __name__ == '__main__':
    main()
