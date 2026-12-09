"""Hyperliquid: чи минулий прибуток гаманця передбачає майбутній (HP1, HP2 — HYPOTHESES.md 09.12.2026). Дані: гілка hl-hist (hl_hist.py)."""
import gzip, io, json, subprocess, sys, calendar, time
import numpy as np
D = 86400_000


def load(path=None):
    raw = open(path, 'rb').read() if path else subprocess.check_output(['git', 'show', 'origin/hl-hist:hist.json.gz'])
    return json.load(gzip.open(io.BytesIO(raw), 'rt'))


def cum(h, t):
    ts = h[:, 0]
    return np.nan if t < ts[0] else float(np.interp(t, ts, h[:, 1]))


def spearman(a, b):
    ra, rb = np.argsort(np.argsort(a)), np.argsort(np.argsort(b)); return float(np.corrcoef(ra, rb)[0, 1])


def main():
    J = load(sys.argv[1] if len(sys.argv) > 1 else None); W = [np.array(w['pnl_h'], float) for w in J['wallets'] if len(w.get('pnl_h') or []) >= 3]
    print('гаманців із кривою прибутку: %d (кандидатів з оборотом >= $50 млн: %s)' % (len(W), J.get('candidates')))
    res = []
    for T in ('2025-06-01', '2025-09-01', '2025-12-01', '2026-03-01', '2026-06-01', '2026-09-01'):
        t0 = calendar.timegm(time.strptime(T, '%Y-%m-%d')) * 1000; rows = []
        for h in W:
            a = cum(h, t0 - 180 * D)
            if not np.isfinite(a):
                continue
            c0 = cum(h, t0); sub = [cum(h, t0 - 120 * D) - a, cum(h, t0 - 60 * D) - cum(h, t0 - 120 * D), c0 - cum(h, t0 - 60 * D)]
            rows.append((c0 - a, cum(h, t0 + 90 * D) - c0, min(sub) > 0))
        R = np.array([(r[0], r[1]) for r in rows]); st = np.array([r[2] for r in rows]); n = len(R)
        if n < 100:
            print(T, 'замало гаманців:', n); continue
        f, e = R[:, 0], R[:, 1]; win = f >= np.percentile(f, 90); lose = f <= np.percentile(f, 10); act = np.abs(e) > 1
        pos = lambda m: (e[m] > 0).mean() * 100 if m.sum() else np.nan
        r = dict(T=T, n=n, base=pos(np.ones(n, bool)), win=pos(win), stab=pos(win & st), nstab=int((win & st).sum()), lose=pos(lose), rho=spearman(f, e),
                 base_act=pos(act), win_act=pos(win & act), lose_act=pos(lose & act), med_win=float(np.median(e[win])), med_all=float(np.median(e[act])) if act.any() else np.nan, sum_win=float(e[win].sum()), sum_lose=float(e[lose].sum()))
        res.append(r)
        print('%s: гаманців %4d | з плюсом далі: усі %2.0f%%, переможці %2.0f%%, стабільні переможці %2.0f%% (%d), найгірші 10%% %2.0f%% | серед активних: усі %2.0f%%, переможці %2.0f%%, найгірші %2.0f%% | кореляція рангів %+.2f | медіана далі: переможці $%.0f | сума далі: переможці $%.1f млн, найгірші $%.1f млн' % (
            T, n, r['base'], r['win'], r['stab'], r['nstab'], r['lose'], r['base_act'], r['win_act'], r['lose_act'], r['rho'], r['med_win'], r['sum_win'] / 1e6, r['sum_lose'] / 1e6))
    if res:
        d1 = [r['win'] - r['base'] for r in res]; d2 = [r['stab'] - r['base'] for r in res if np.isfinite(r['stab'])]
        print('\nHP1: переможці мінус усі = %+.1f в.п. у середньому; більше в %d із %d → %s' % (np.mean(d1), sum(x > 0 for x in d1), len(d1), 'ПРОЙДЕНО' if np.mean(d1) >= 10 and sum(x > 0 for x in d1) >= 5 else 'не пройдено'))
        print('HP2: стабільні переможці мінус усі = %+.1f в.п.; більше в %d із %d → %s' % (np.mean(d2), sum(x > 0 for x in d2), len(d2), 'ПРОЙДЕНО' if np.mean(d2) >= 15 and sum(x > 0 for x in d2) >= 5 else 'не пройдено'))
        print('найгірші 10%% мінус усі = %+.1f в.п.' % np.mean([r['lose'] - r['base'] for r in res]))


if __name__ == '__main__':
    main()
