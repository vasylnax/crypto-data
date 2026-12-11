"""DX (HYPOTHESES.md 11.12.2026): рухомі виходи — тейк, що залежить від часу в угоді. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/dx_run.py"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
from numba import njit
import st_lib as S, l1a_run as A, ws2_search as W


@njit(cache=True)
def dyn(h, l, c, P, i, side, stop, tp, hold, mode, a, b, COST, SLIP, tail):
    """Вхід за c[i]. mode: 0 база; 1 тейк знижується лінійно до a*tp (старт із частки строку b); 2 після a*hold тейк = b*tp; 3 у момент a*hold |результат| <= b → вихід;
    4 у момент a*hold результат < 0 → вихід; 5 на кінець строку результат >= a*tp → ще hold зі стопом у беззбитку. Повертає (результат, година виходу)."""
    e = c[i]; N = len(c)
    if not (e > 0):
        return np.nan, -1
    H2 = hold * 2 if mode == 5 else hold; end = i + hold
    if end + 1 >= N:
        if not tail or i + 2 >= N:
            return np.nan, -1
        end = N - 1
    last = min(i + H2, N - 1); P0 = P[i + 1]; st = stop; ext_on = False; pc = 0.0; tcheck = i + int(a * hold)
    j = i + 1
    while j <= last:
        hj = h[j]; lj = l[j]; cj = c[j]; el = j - i
        tpj = tp
        if mode == 1:
            s0 = b * hold
            if el > s0:
                tpj = tp * (1 - (1 - a) * min(1.0, (el - s0) / max(hold - s0, 1.0)))
        elif mode == 2 and el > a * hold:
            tpj = b * tp
        if tpj < tp and pc >= tpj and el > 1:
            return pc - COST - side * (P[j] - P0), j
        if hj > 0 and lj > 0:
            adv = 1 - lj / e if side > 0 else hj / e - 1; fav = hj / e - 1 if side > 0 else 1 - lj / e
            if adv >= st:
                return -st - SLIP - COST - side * (P[j] - P0), j
            if fav >= tpj:
                return tpj - COST - side * (P[j] - P0), j
        if cj > 0:
            pc = side * (cj / e - 1)
            if mode == 3 and j == tcheck and abs(pc) <= b:
                return pc - COST - side * (P[min(j + 1, N - 1)] - P0), j
            if mode == 4 and j == tcheck and pc < 0:
                return pc - COST - side * (P[min(j + 1, N - 1)] - P0), j
        if j == end and not ext_on:
            if mode == 5 and pc >= a * tp and end == i + hold and last > end:
                ext_on = True; st = 0.0
            else:
                break
        j += 1
    q = min(j, last)
    while q > i and not (c[q] > 0):
        q -= 1
    if q == i:
        return np.nan, -1
    return side * (c[q] / e - 1) - COST - side * (P[min(q + 1, N - 1)] - P0), min(j, last)


def variants(T, H):
    V = [('база', (0, 0, 0, 1))]
    for k in (0.5, 0.25, 0.0):
        for s0 in (0.0, 0.5):
            V.append(('А тейк плавно до %.0f%% %s' % (k * T * 100, 'одразу' if s0 == 0 else 'з половини строку'), (1, k, s0, 1)))
    for n in (0.25, 0.5):
        for k in (0.5, 0.25):
            V.append(('Б після %d діб тейк %.0f%%' % (n * H / 24, k * T * 100), (2, n, k, 1)))
    for n in (0.25, 0.5):
        for bnd in (0.05, 0.10):
            V.append(('В на %d-ту добу в межах ±%d%% → вихід' % (n * H / 24, bnd * 100), (3, n, bnd, 1)))
    for n in (0.25, 0.5):
        V.append(('Г на %d-ту добу в мінусі → вихід' % (n * H / 24), (4, n, 0, 1)))
    for x in (0.0, 0.25):
        V.append(('Д у кінці ≥ %+.0f%% → ще %d діб, стоп у беззбитку' % (x * T * 100, H / 24), (5, x, 0, 1)))
    V.append(('Е строк удвічі довший', (0, 0, 0, 2)))
    return V

NEI = {1: [(1, 2), (3, 4), (5, 6), (1, 3), (3, 5), (2, 4), (4, 6)], 7: [(7, 8), (9, 10), (7, 9), (8, 10)], 11: [(11, 12), (13, 14), (11, 13), (12, 14)], 15: [(15, 16)], 17: [(17, 18)]}


def neigh_ok(ok):
    out = dict.fromkeys(range(len(ok)), False)
    for prs in NEI.values():
        for x, y in prs:
            if ok[x] and ok[y]:
                out[x] = out[y] = True
    return out


def paths(ci):
    names = S.all_names(); df = S.load_st(names[ci]); df = df.loc[:df.c.last_valid_index()]
    return int(df.index[0]), tuple(df[q].values.astype(np.float64) for q in ('h', 'l', 'c')), np.cumsum(df.fr.values.astype(np.float64))


def panel():
    X, O, ci, t, yr, tr, te, tix, base = W.prep(); full = tr | te
    ge = lambda f, th: np.nan_to_num(X[f], nan=-np.inf) >= th; le = lambda f, th: np.nan_to_num(X[f], nan=np.inf) <= th
    R = [('CR шорт', ge('crowd', 2.873) & ge('loi', 7.1004), -1, (0.5, 0.5, 720)), ('PS шорт', ge('dtop24', 0.2069) & le('snet24', -0.04195) & ge('npump90', 3), -1, (0.5, 0.15, 336)),
         ('LF лонг', le('loi', 6.5383) & le('lcap', 8.01) & ge('fsum168', 0.287), 1, (0.5, 1.0, 720))]
    for lab, m, side, (st, tp, hd) in R:
        idx = S.dedup_rows(ci, t, np.flatnonzero(full & m), 168); V = variants(tp, hd); res = np.full((len(idx), len(V)), np.nan); dur = np.full((len(idx), len(V)), np.nan); tl = X['tail'][idx] > 0
        for c_ in np.unique(ci[idx]):
            t0, (h, l, c), P = paths(int(c_))
            for k in np.flatnonzero(ci[idx] == c_):
                i = int(t[idx[k]]) - t0
                for v, (nm, (mode, a, b, hm)) in enumerate(V):
                    r, jx = dyn(h, l, c, P, i, side, st, tp, hd * hm, mode, a, b, S.COST, S.SLIP, bool(tl[k])); res[k, v] = r; dur[k, v] = (jx - i) / 24 if jx >= 0 else np.nan
        ref = O[side][idx, S.exit_index(side, st, tp, hd)].astype(float); good = np.isfinite(res).all(1); a_ = (yr[idx] < 2) & good; b_ = (yr[idx] == 2) & good
        print('\n%s (стоп %d / тейк %d%% / %d діб): %d угод навчання, %d останній рік. Перевірка рушія: база %+.2f%% проти записаного %+.2f%% (макс. розбіжність на угоді %.4f)' % (
            lab, st * 100, tp * 100, hd / 24, a_.sum(), b_.sum(), np.nanmean(res[:, 0]) * 100, np.nanmean(ref) * 100, np.nanmax(np.abs(res[:, 0] - ref))))
        M = lambda mk: (res[mk].mean(0) * 100, res[mk].mean(0) * 100 / dur[mk].mean(0), dur[mk].mean(0)); ma, da, ua = M(a_); mb, db, ub = M(b_)
        ok = [bool(v and ma[v] >= ma[0] and da[v] >= da[0] and mb[v] >= mb[0] and db[v] >= db[0] and (ma[v] >= 1.15 * ma[0] or da[v] >= 1.15 * da[0]) and (mb[v] >= 1.15 * mb[0] or db[v] >= 1.15 * db[0])) for v in range(len(V))]; nb = neigh_ok(ok)
        print('  %-48s | %-27s | %-27s | %s' % ('вихід', 'навчання: угода / день / діб', 'останній рік: угода / день / діб', 'критерій'))
        for v, (nm, _) in enumerate(V):
            print('  %-48s | %+6.2f%% / %+5.2f%% / %5.1f    | %+6.2f%% / %+5.2f%% / %5.1f    | %s' % (nm, ma[v], da[v], ua[v], mb[v], db[v], ub[v], 'БАЗА' if v == 0 else 'ТАК + сусід' if ok[v] and nb[v] else 'так, без сусіда' if ok[v] else ''))


def l1():
    USD = 750.0; Y = [('Р1', A.D(2023, 11, 1), A.D(2024, 11, 1)), ('Р2', A.D(2024, 11, 1), A.D(2025, 11, 1)), ('Р3', A.D(2025, 11, 1), A.D(2027, 1, 1))]
    H = A.load(); G = H[A.mask(H, om=0.4)]; V = variants(1.0, 720); rows = []; RR = [[] for _ in V]; TX = [[] for _ in V]
    for ci, g in G.groupby('ci'):
        t0, (h, l, c), P = paths(int(ci)); tail = bool(g['tail'].iloc[0] > 0)
        for t in g.t.values:
            rows.append((int(t), ci))
            for v, (nm, (mode, a, b, hm)) in enumerate(V):
                r, jx = dyn(h, l, c, P, int(t) - t0, 1, 0.30, 1.0, 720 * hm, mode, a, b, S.COST, S.SLIP, tail); RR[v].append(r); TX[v].append(jx + t0 if jx >= 0 else -1)
    C = pd.DataFrame(rows, columns=['t', 'ci']); rng = np.random.default_rng(9); orders = [np.lexsort((rng.random(len(C)), C.t.values)) for _ in range(10)]; tt, cc = C.t.values, C.ci.values; res = []
    for v in range(len(V)):
        r = np.array(RR[v]); tx = np.array(TX[v]); out = []
        for o in orders:
            opn = {}; last = {}; tr = []
            for i in o:
                if tx[i] < 0 or not np.isfinite(r[i]):
                    continue
                t = tt[i]; ci = cc[i]
                for q in [q for q, x in opn.items() if x <= t]:
                    del opn[q]
                if ci in opn or t < last.get(ci, -10 ** 9) + 168 or len(opn) >= 8:
                    continue
                opn[ci] = tx[i]; last[ci] = t; tr.append((t, r[i], tx[i]))
            T = np.array(tr); eq = np.cumsum(T[np.argsort(T[:, 2]), 1] * USD); d = dict(n=len(T), m=T[:, 1].mean() * 100, usd=T[:, 1].sum() * USD, dd=(np.maximum.accumulate(eq) - eq).max(), days=(T[:, 2] - T[:, 0]).mean() / 24)
            for nm, a, b in Y:
                d[nm] = T[(T[:, 0] >= a) & (T[:, 0] < b), 1].sum() * USD
            out.append(d)
        res.append({q: float(np.median([x[q] for x in out])) for q in out[0]})
    b = res[0]; ok = [bool(v and x['usd'] >= 1.15 * b['usd'] and all(x[y] >= b[y] for y in ('Р1', 'Р2', 'Р3')) and x['dd'] <= b['dd']) for v, x in enumerate(res)]; nb = neigh_ok(ok)
    print('\nL1 (поріг 0.40, 8 слотів по $750; база стоп 30 / тейк 100%% / 30 діб). Перевірка рушія: база %+.0f $ проти записаних +33,016' % b['usd'])
    print('  %-48s %5s %8s %9s | %8s %8s %8s | %8s | %5s | %s' % ('вихід', 'угод', 'на угоду', 'разом $', 'Р1 $', 'Р2 $', 'Р3 $', 'просадка', 'діб', 'критерій'))
    for v, (nm, _) in enumerate(V):
        x = res[v]; print('  %-48s %5.0f %+7.1f%% %+9.0f | %+8.0f %+8.0f %+8.0f | %8.0f | %5.1f | %s' % (nm, x['n'], x['m'], x['usd'], x['Р1'], x['Р2'], x['Р3'], x['dd'], x['days'], 'БАЗА' if v == 0 else 'ТАК + сусід' if ok[v] and nb[v] else 'так, без сусіда' if ok[v] else ''))


if __name__ == '__main__':
    assert S.CG3
    panel(); l1()
