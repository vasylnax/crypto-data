"""TICK-1 (HYPOTHESES.md 14.12.2026): що видно в секундних угодах перед пампом. Дані: гілка bt-tick (розпакована в /tmp/tick). python3 research/tick_run.py"""
import json, os, sys
import numpy as np, pandas as pd

D = '/tmp/tick'; WIN = ((-3600, -1800, '−60…−30 хв'), (-1800, -600, '−30…−10 хв'), (-600, -60, '−10…−1 хв'))


def dense(sym, days):
    days = sorted(days); s0 = int(pd.Timestamp(days[0]).timestamp()); n = 86400 * len(days); px = np.full(n, np.nan); buy = np.zeros(n); sell = np.zeros(n); ok = 0
    for k, d in enumerate(days):
        p = os.path.join(D, '%s_%s.npz' % (sym, d))
        if int(pd.Timestamp(d).timestamp()) != s0 + 86400 * k or not os.path.exists(p):
            continue
        z = np.load(p); i = z['sec'] - s0; m = (i >= 0) & (i < n); i = i[m]; px[i] = z['px'][m]; buy[i] = z['buy'][m]; sell[i] = z['sell'][m]; ok += 1
    return s0, pd.Series(px).ffill().values, buy, sell, ok == len(days)


def t0_find(px, a, b):
    med = pd.Series(px).rolling(1800, min_periods=600).median().shift(1).values; i = np.flatnonzero(px[a:b] >= 1.03 * med[a:b])
    return a + int(i[0]) if len(i) else None


def windows(px, buy, sell, T):
    out = []
    if T - 13 * 3600 < 0:
        return None
    base = slice(T - 13 * 3600, T - 3600); thr = np.quantile(buy[base], .999); vol = buy + sell; cs = np.r_[0, np.cumsum(vol)]
    for a, b, _ in WIN:
        B = buy[T + a:T + b].sum(); Sx = sell[T + a:T + b].sum(); L = b - a; st = np.arange(T - 13 * 3600, T - 3600 - L, 60); ref = np.median(cs[st + L] - cs[st])
        out += [(B - Sx) / (B + Sx) if B + Sx > 0 else np.nan, (B + Sx) / ref if ref > 0 else np.nan, int((buy[T + a:T + b] >= max(thr, 1)).sum())]
    return out


def triggers(px, buy, sell):
    n = len(px) // 60; b = buy[:n * 60].reshape(n, 60).sum(1); s = sell[:n * 60].reshape(n, 60).sum(1); v = b + s
    med = pd.Series(v).rolling(720, min_periods=360).median().shift(1).values
    hit = np.flatnonzero((b >= 5 * med) & (med > 0) & ((b - s) / np.maximum(v, 1e-9) >= .3)); out = []; last = -10**9
    for m in hit:
        if m - last < 60:
            continue
        last = m; e = (m + 1) * 60
        if e >= len(px) or not np.isfinite(px[e]):
            continue
        r = [px[e + k] / px[e] - 1 - .001 if e + k < len(px) else np.nan for k in (600, 3600, 14400)]; out.append((e, *r))
    return out


if __name__ == '__main__':
    plan = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tick_plan.json'))); EV = []; CT = []; TR = []; lead = []
    for p in plan:
        T = pd.Timestamp(p['t'] * 3600, unit='s'); dv = sorted(d for d in p['days'] if pd.Timestamp(d) >= T.normalize() - pd.Timedelta(days=1)); dc = sorted(d for d in p['days'] if d not in dv)
        s0, px, buy, sell, ok = dense(p['sym'], dv); c0, cpx, cbuy, csell, cok = dense(p['sym'], dc)
        if not ok:
            print(p['sym'], 'немає даних події'); continue
        h = p['t'] * 3600 - s0; T0 = t0_find(px, h - 3600, h + 3600)
        if T0 is None:
            print(p['sym'], 'T0 не знайдено'); continue
        w = windows(px, buy, sell, T0)
        if w is None:
            print(p['sym'], 'замало історії до T0'); continue
        EV.append(w); peak = np.nanmax(px[T0:T0 + 3600]) / np.median(px[T0 - 1800:T0]) - 1
        tr = triggers(px, buy, sell); near = [x for x in tr if T0 - 3600 <= x[0] <= T0 + 600]
        if near:
            e = near[0]; lead.append((p['sym'], (T0 - e[0]) / 60, px[e[0]] / np.median(px[T0 - 1800:T0]) - 1, peak, e[1], e[2], e[3]))
        else:
            lead.append((p['sym'], np.nan, np.nan, peak, np.nan, np.nan, np.nan))
        TR += [('подія', p['sym'], *x[1:]) for x in near] + [('до пампу', p['sym'], *x[1:]) for x in tr if x[0] < T0 - 3 * 3600]
        if cok:
            Tc = T0 + s0 - 7 * 86400 - c0; wc = windows(cpx, cbuy, csell, Tc)
            if wc is not None:
                CT.append(wc)
            TR += [('контроль', p['sym'], *x[1:]) for x in triggers(cpx, cbuy, csell)]
    EV = np.array(EV, float); CT = np.array(CT, float); print('подій', len(EV), 'контролів', len(CT))
    for k, (_, _, lab) in enumerate(WIN):
        f = lambda A, j: (np.nanmedian(A[:, 3 * k + j]), np.nanmean(A[:, 3 * k + j]))
        print('%s | перекіс покупок: подія медіана %+.2f, контроль %+.2f | обсяг до звичного: подія ×%.1f (середнє ×%.1f), контроль ×%.1f | великих секунд: подія %.1f у середньому (хоч одна у %.0f%% подій), контроль %.1f (%.0f%%)' % (
            lab, f(EV, 0)[0], f(CT, 0)[0], f(EV, 1)[0], f(EV, 1)[1], f(CT, 1)[0], f(EV, 2)[1], (EV[:, 3 * k + 2] > 0).mean() * 100, f(CT, 2)[1], (CT[:, 3 * k + 2] > 0).mean() * 100))
    L = pd.DataFrame(lead, columns=['s', 'lead', 'moved', 'peak', 'r10', 'r60', 'r240']); got = L.lead.notna()
    print('детектор спрацював біля пампу в %d із %d подій; до T0 (раніше) — у %d; медіана випередження %.1f хв; ціна вже пройшла (медіана) %+.1f%%; пік за годину після T0 (медіана, від бази) %+.1f%%' % (got.sum(), len(L), (L.lead > 0).sum(), L.lead[got].median(), L.moved[got].median() * 100, L.peak.median() * 100))
    print('  покупка в наступну секунду після спрацювання біля пампу: 10 хв %+.2f%% (медіана %+.2f%%), 60 хв %+.2f%% (%+.2f%%), 4 год %+.2f%% (%+.2f%%); плюсових за 60 хв %.0f%%' % (L.r10.mean() * 100, L.r10.median() * 100, L.r60.mean() * 100, L.r60.median() * 100, L.r240.mean() * 100, L.r240.median() * 100, (L.r60[got] > 0).mean() * 100))
    T = pd.DataFrame(TR, columns=['k', 's', 'r10', 'r60', 'r240'])
    for k, g in list(T.groupby('k')) + [('УСІ', T)]:
        r = g.r60.dropna(); print('  спрацювань «%s»: %d | 10 хв %+.2f%% | 60 хв %+.2f%% (медіана %+.2f%%, плюсових %.0f%%, t %+.1f) | 4 год %+.2f%%' % (k, len(g), g.r10.mean() * 100, r.mean() * 100, r.median() * 100, (r > 0).mean() * 100, r.mean() / r.std() * np.sqrt(len(r)) if len(r) > 2 else 0, g.r240.mean() * 100))
    if '-v' in sys.argv:
        print(L.round(3).to_string())
