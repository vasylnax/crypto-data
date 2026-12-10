"""L1E (HYPOTHESES.md 10.12.2026): варіанти входу в лонг L1 на хвилинних шляхах."""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
import l1_m1 as M

D1 = 1440


def after(P, k0, e):
    """Від входу на хвилині k0 за ціною e (відносно ціни сигналу): стоп 30 / тейк 100 / 30 днів. Повертає (результат, хв виходу)."""
    h, l, c = P[:, 0], P[:, 1], P[:, 2]; S, T = e * 0.7, e * 2.0; end = min(len(c) - 1, k0 + 30 * D1); prev = c[k0] if np.isfinite(c[k0]) else e
    for j in range(k0 + 1, end + 1):
        if not np.isfinite(l[j]):
            continue
        if l[j] <= S:
            return min(S, prev) * (1 - M.SLIP) / e - 1, j
        if h[j] >= T:
            return 1.0, j
        prev = c[j]
    ok = np.flatnonzero(np.isfinite(c[:end + 1])); return c[ok[-1]] / e - 1, int(ok[-1])


def market(P, k):
    c = P[:, 2]; ok = np.flatnonzero(np.isfinite(c[k:k + 60]))
    return (k + int(ok[0]), c[k + int(ok[0])] * (1 + M.ESLIP)) if len(ok) else None


def limit(P, lvl, wait):
    l = P[:, 1]; hit = np.flatnonzero(np.nan_to_num(l[5:5 + wait * D1], nan=9) <= lvl)
    return (5 + int(hit[0]), lvl) if len(hit) else None


def confirm(P, up, wait):
    h = P[:, 0]; hit = np.flatnonzero(np.nan_to_num(h[5:5 + wait * D1], nan=-9) >= up)
    if not len(hit):
        return None
    k = 5 + int(hit[0]); return (k, up * (1 + M.ESLIP))


def main():
    data = M.load(); ev = pd.read_csv('research/replay/l1_events.csv'); src = {(r.sym, int(r.t)): r.src for r in ev.itertuples()}
    V = {'E0 по ринку (зараз)': lambda P: [(1.0, market(P, 5))]}
    for d in (0.03, 0.05, 0.08, 0.10, 0.15):
        for w in (1, 3):
            V['лімітка −%d%%, чекає %d д' % (d * 100, w)] = (lambda d, w: lambda P: [(1.0, limit(P, 1 - d, w))])(d, w)
    for u in (0.05, 0.10):
        V['підтвердження +%d%% за 3 д' % (u * 100)] = (lambda u: lambda P: [(1.0, confirm(P, 1 + u, 3))])(u)
    V['затримка 24 год'] = lambda P: [(1.0, market(P, 5 + D1))]
    V['затримка 72 год'] = lambda P: [(1.0, market(P, 5 + 3 * D1))]
    V['½ по ринку + ½ лімітка −10%'] = lambda P: [(0.5, market(P, 5)), (0.5, limit(P, 0.9, 3))]
    rows = []
    for s, t, px, P in data:
        per = src.get((s, t), '')[:2]
        for name, fn in V.items():
            tot = 0.0; used = 0.0; days = []
            for w, ent in fn(P):
                if ent is None:
                    continue
                k0, e = ent; r, ke = after(P, k0, e)
                f = M.fund(s, t, t + 1 + k0 // 60, t + 1 + ke // 60)
                tot += w * (r - M.COST - f); used += w; days.append((ke - k0) / D1)
            rows.append(dict(v=name, per=per, sig=tot, filled=used > 0, trade=tot / used if used else np.nan, days=np.mean(days) if days else np.nan))
    R = pd.DataFrame(rows)
    pd.set_option('display.width', 220)
    out = []
    for name in V:
        x = R[R.v == name]; f = x[x.filled]
        out.append(dict(variant=name, fill=f.shape[0] / len(x) * 100, per_signal=x.sig.mean() * 100, p1=x[x.per == 'П1'].sig.mean() * 100, ly=x[x.per == 'ос'].sig.mean() * 100,
                        per_trade=f.trade.mean() * 100, no5=f.trade.sort_values().iloc[:-5].mean() * 100, win=(f.trade > 0).mean() * 100, days=f.days.mean()))
    O = pd.DataFrame(out); b = O.iloc[0]
    O['краще E0 в обох'] = np.where((O.p1 > b.p1) & (O.ly > b.ly) & (O.index > 0), 'так', '')
    print(O.round(1).to_string(index=False))


if __name__ == '__main__':
    main()
