"""LH (HYPOTHESES.md 11.12.2026): пошук довгих угод (30/60/90 діб, великі стопи й тейки). Спершу lh_build.py. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/lh_search.py"""
import os, sys, time, pickle, itertools; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from numba import njit
import st_lib as S, ws2_search as W, lh_build as LB

OUT = os.environ.get('WS2_OUT', '/tmp/ws3'); HOLDS = LB.HOLDS; MIN_N, MIN_Y, M_MIN, X_MIN, T_MIN = 150, 40, 0.20, 0.10, 3.0


def exit_name(side, e):
    ST, TP = (LB.L_ST, LB.L_TP) if side > 0 else (LB.S_ST, LB.S_TP); a, b = divmod(e, len(TP))
    return 'стоп %s, тейк %s' % ('%d%%' % (ST[a] * 100) if ST[a] < 1e6 else 'нема', '%d%%' % (TP[b] * 100) if TP[b] < 1e6 else 'нема')


@njit(cache=True)
def kern(O, Xc, idx, yr, mon):
    """По кожному виходу: n, сума результату й надлишку за роками 0/1/2; t надлишку на навчанні (роки 0–1) по місяцях входу."""
    E = O.shape[1]; n = np.zeros(3); sm = np.zeros((3, E)); sx = np.zeros((3, E)); nm = 0; lastm = -1
    cs = np.zeros(E); s1 = np.zeros(E); s2 = np.zeros(E)
    for k in range(len(idx)):
        i = idx[k]; y = yr[i]
        if y < 0:
            continue
        n[y] += 1
        for e in range(E):
            sm[y, e] += O[i, e]; sx[y, e] += Xc[i, e]
    # кластери: місяць входу (idx впорядковано за монетою, тож збираємо через словник-масив)
    mmin = 10 ** 9; mmax = -1
    for k in range(len(idx)):
        i = idx[k]
        if yr[i] == 0 or yr[i] == 1:
            if mon[i] < mmin:
                mmin = mon[i]
            if mon[i] > mmax:
                mmax = mon[i]
    tt = np.zeros(E)
    if mmax >= mmin:
        G = np.zeros((mmax - mmin + 1, E)); used = np.zeros(mmax - mmin + 1, np.bool_)
        for k in range(len(idx)):
            i = idx[k]
            if yr[i] == 0 or yr[i] == 1:
                g = mon[i] - mmin; used[g] = True
                for e in range(E):
                    G[g, e] += Xc[i, e]
        ng = used.sum()
        if ng > 2:
            for e in range(E):
                mu = 0.0
                for g in range(len(used)):
                    if used[g]:
                        mu += G[g, e]
                mu /= ng; v = 0.0
                for g in range(len(used)):
                    if used[g]:
                        v += (G[g, e] - mu) ** 2
                sd = np.sqrt(v / (ng - 1))
                tt[e] = mu / (sd / np.sqrt(ng)) if sd > 0 else 0.0
    return n, sm, sx, tt


def main():
    t0 = time.time(); X, OL, OS, ci, t = W.load(); del OL, OS; Z = np.load(OUT + '/lh.npz'); keep = Z['keep']; ci, t = ci[keep], t[keep]; X = {k: v[keep] for k, v in X.items()}
    R = {1: Z['RL'], -1: Z['RS']}; nH = len(HOLDS); D = {}
    for hi, H in enumerate(HOLDS):
        cols = {sd: np.arange(R[sd].shape[1])[hi::nH] for sd in (1, -1)}; valid = np.isfinite(R[1][:, cols[1]]).all(1) & np.isfinite(R[-1][:, cols[-1]]).all(1)
        yr = np.where(~valid, -1, np.where(t < S.T_Y2, 0, np.where(t < S.T_L - H, 1, np.where(t >= S.T_L, 2, -1)))).astype(np.int64); ut, tix = np.unique(t, return_inverse=True); d = dict(yr=yr, valid=valid)
        for sd in (1, -1):
            O = np.ascontiguousarray(R[sd][:, cols[sd]]).astype(np.float32); B = np.zeros((len(ut), O.shape[1]), np.float32); cnt = np.maximum(np.bincount(tix[valid], minlength=len(ut)), 1)
            for e in range(O.shape[1]):
                B[:, e] = np.bincount(tix[valid], weights=O[valid, e], minlength=len(ut)) / cnt
            d[sd] = (np.nan_to_num(O), np.nan_to_num(O - B[tix]).astype(np.float32))
        D[hi] = d
    tr = D[0]['yr'] >= 0; tr &= D[0]['yr'] < 2; C, MK = W.conditions(X, tr); nC = len(C); mon = (t // 720).astype(np.int64)
    print('рядків %d, умов %d; навчання/перевірка за строками: %s; %d с' % (len(t), nC, [(int((D[h]['yr'] >= 0).sum() - (D[h]['yr'] == 2).sum()), int((D[h]['yr'] == 2).sum())) for h in D], time.time() - t0), flush=True)
    res = []; cnt = dict(rules=0, combos=0)

    def ev(rule, m):
        base_idx = np.flatnonzero(m)
        if len(base_idx) < MIN_N:
            return
        cnt['rules'] += 1
        for hi, H in enumerate(HOLDS):
            d = D[hi]; idx = base_idx[d['yr'][base_idx] >= 0]
            if len(idx) < MIN_N:
                continue
            idx = S.dedup_rows(ci, t, idx, int(H))
            for sd in (1, -1):
                O, Xc = d[sd]; n, sm, sx, tt = kern(O, Xc, idx, d['yr'], mon); cnt['combos'] += O.shape[1]
                if n[0] < MIN_Y or n[1] < MIN_Y or n[0] + n[1] < MIN_N:
                    continue
                ntr = n[0] + n[1]; mtr = (sm[0] + sm[1]) / ntr; x0 = sx[0] / n[0]; x1 = sx[1] / n[1]
                ok = (mtr >= M_MIN) & (x0 >= X_MIN) & (x1 >= X_MIN) & (tt >= T_MIN) & (sm[0] > 0) & (sm[1] > 0)
                if not ok.any():
                    continue
                e = int(np.argmax(np.where(ok, tt, -9)))
                res.append(dict(rule=rule, side=sd, hi=hi, e=e, n0=int(n[0]), n1=int(n[1]), n2=int(n[2]), m=float(mtr[e]), m0=float(sm[0][e] / n[0]), m1=float(sm[1][e] / n[1]), x0=float(x0[e]), x1=float(x1[e]), t=float(tt[e]),
                                nexits=int(ok.sum()), m2=float(sm[2][e] / n[2]) if n[2] else np.nan, x2=float(sx[2][e] / n[2]) if n[2] else np.nan))

    for a in range(nC):
        ev((a,), MK[a])
    print('одна умова: правил %d, пройшло відбір %d; %d с' % (cnt['rules'], len(res), time.time() - t0), flush=True)
    for a, b in itertools.combinations(range(nC), 2):
        if C[a][0] == C[b][0]:
            continue
        ev((a, b), MK[a] & MK[b])
    print('з парами: правил %d, комбінацій (правило × сторона × вихід) %d, записів, що пройшли відбір на навчанні: %d; %d с' % (cnt['rules'], cnt['combos'], len(res), time.time() - t0), flush=True)
    pickle.dump(dict(res=res, C=C, cnt=cnt), open(OUT + '/lh_res.pkl', 'wb'))


if __name__ == '__main__':
    assert S.CG3; main()
