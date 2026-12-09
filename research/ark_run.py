"""AK1: великий приплив монети на біржі (Arkham, добові потоки) → шорт ф'ючерсу. Постановка і критерії — HYPOTHESES.md (09.12.2026). Дані: гілка bt-ark (flows.json.gz), годинні /tmp/bth_*."""
import gzip, io, json, os, re, subprocess, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd, crowd_run as C


def load():
    return json.load(gzip.open(io.BytesIO(subprocess.check_output(['git', 'show', 'origin/bt-ark:flows.json.gz'])), 'rt'))


def daily(tok):
    d = {}
    for rows in tok['flows'].values():
        for day, i, o in rows:
            k = int(pd.Timestamp(day).value // 86400_000_000_000); a = d.setdefault(k, [0.0, 0.0]); a[0] += i; a[1] += o
    ks = sorted(d); return np.array(ks), np.array([d[k][0] for k in ks]), np.array([d[k][1] for k in ks])


def main():
    J = load(); T = J['tokens']; print('монет знайдено в Arkham: %d, не знайдено: %d' % (len(T), len(J['missing'])))
    ev = {k: [] for k in ('A', 'B', 'cA', 'cB', 'outA')}; desc = []; used = 0; bad_px = 0; names = []
    for sym, tok in T.items():
        try:
            D = C.series(sym)
        except Exception:  # noqa: BLE001
            continue
        mult = float(re.match(r'^(1000000|10000|1000)?', sym).group(1) or 1); pa = tok.get('price') or 0; pf = float(D.c.iloc[-1]) / mult
        if not pa or not (0.4 <= pa / pf <= 2.5):
            bad_px += 1; continue                                 # тикер збігся з чужим токеном
        days, fin, fout = daily(tok)
        if len(days) < 60:
            continue
        used += 1; idx = D.index.values; qv = D.qv.values; c = D.c.values; pos = {int(h): i for i, h in enumerate(idx)}; last = {'e': -99, 'o': -99}
        for j in range(44, len(days)):
            d = int(days[j]); i = pos.get((d + 1) * 24)
            if i is None or i < 24 or i + 2 >= len(c) or days[j] - days[j - 30] != 30:
                continue
            vol = float(np.nansum(qv[i - 24:i]))
            if vol < 5e6:
                continue
            med = float(np.median(fin[j - 30:j])); net = fin[j] - fout[j]; t = int(idx[i])
            if d % 7 == 3:
                ev['cA'].append((C.short(D, i, 0.08, 0.12, 72)[0], t)); ev['cB'].append((C.short(D, i, 0.15, 0.30, 168)[0], t))
            if fin[j] >= 5 * max(med, 1) and net >= 3e5 and net >= 0.5 * fin[j] and d - last['e'] >= 7:
                last['e'] = d; a = C.short(D, i, 0.08, 0.12, 72)[0]; ev['A'].append((a, t)); ev['B'].append((C.short(D, i, 0.15, 0.30, 168)[0], t))
                fw = [c[min(i + h, len(c) - 1)] / D.o.values[i] - 1 for h in (24, 72, 168)]; desc.append((net / vol, fin[j] / max(med, 1), *fw)); names.append((sym, str(pd.Timestamp(d, unit='D').date()), round(net / 1e6, 2), round(fin[j] / max(med, 1)), round(a * 100, 1)))
            mo = float(np.median(fout[j - 30:j]))
            if fout[j] >= 5 * max(mo, 1) and -net >= 3e5 and -net >= 0.5 * fout[j] and d - last['o'] >= 7:
                last['o'] = d; ev['outA'].append((C.short(D, i, 0.08, 0.12, 72)[0], t))
    print('монет у розрахунку: %d; відсіяно за ціною (чужий токен із тим самим тикером): %d' % (used, bad_px))
    print('ОСНОВНИЙ ТЕСТ. Зарахування AK1-A: середнє >= +1.0%, t >= 2.5, плюс в обох половинах, краще за контроль на >= 1 в.п.')
    print(C.line('AK1-A великий приплив на біржі → шорт 8/12/72 год', ev['A'])); print(C.line('контроль: звичайні дні, 8/12/72 год', ev['cA']))
    print(C.line('AK1-B шорт 15/30/7 діб', ev['B'])); print(C.line('контроль: звичайні дні, 15/30/7 діб', ev['cB']))
    print('ОПИСОВО'); print(C.line('великий ВІДПЛИВ з бірж → шорт 8/12/72 год', ev['outA']))
    if desc:
        Z = np.array(desc); print('рух ціни після події (без витрат): 24 год %+.2f%%, 72 год %+.2f%%, 7 діб %+.2f%%; медіани %+.2f%% / %+.2f%% / %+.2f%%' % (*(Z[:, 2:].mean(0) * 100), *(np.median(Z[:, 2:], 0) * 100)))
        A = np.array([x[0] for x in ev['A']]); big = Z[:, 0] >= np.median(Z[:, 0]); print('приплив відносно обсягу торгів: більша половина %+.2f%% (n=%d), менша %+.2f%% (n=%d)' % (np.nanmean(A[big]) * 100, big.sum(), np.nanmean(A[~big]) * 100, (~big).sum()))
        N = pd.DataFrame(names, columns=['монета', 'доба', 'чистий приплив $млн', 'разів від звичайного', 'результат %']); print('останні події:'); print(N.sort_values('доба').tail(12).to_string(index=False))


if __name__ == '__main__':
    main()
