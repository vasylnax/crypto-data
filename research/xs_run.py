"""XS (HYPOTHESES.md 11.12.2026): ринково-нейтральний портфель «лонг верхньої групи / шорт нижньої» за однією ознакою. python3 research/xs_run.py search | test"""
import math, os, pickle, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
import st_lib as S, ws2_search as W

MKT = {'btc24', 'mkt24', 'btc168', 'mkt168'}; FE = [f for f in S.FEAT if f not in MKT]
HOR = {168: (S.exit_index(1, 0.5, 1e9, 168), S.exit_index(-1, 0.5, 1e9, 168)), 72: (S.exit_index(1, 0.5, 1e9, 72), S.exit_index(-1, 0.5, 1e9, 72))}
GR = ('q20', 'n10')


def series(X, O, t, full, f, hold, grp):
    """Результати по періодах для напрямку «+»: (час, лонг-нога, шорт-нога, ринок лонг, ринок шорт, n). Напрямок «−» рахується окремо (ноги міняються)."""
    eL, eS = HOR[hold]; m = full & (t % hold == 0) & np.isfinite(X[f]); idx = np.flatnonzero(m); o = idx[np.argsort(t[idx], kind='stable')]
    tt = t[o]; st = np.flatnonzero(np.r_[True, tt[1:] != tt[:-1]]); en = np.r_[st[1:], len(o)]; out = []
    for a, b in zip(st, en):
        n = b - a
        if n < 50:
            continue
        ii = o[a:b]; r = np.argsort(X[f][ii], kind='stable'); k = max(int(n * 0.2), 1) if grp == 'q20' else 10
        lo, hi = ii[r[:k]], ii[r[-k:]]
        out.append((tt[a], O[1][hi, eL].mean(), O[-1][lo, eS].mean(), O[1][lo, eL].mean(), O[-1][hi, eS].mean(), O[1][ii, eL].mean(), O[-1][ii, eS].mean(), n))
    A = np.array(out, float)
    return pd.DataFrame(A, columns=['t', 'L_hi', 'S_lo', 'L_lo', 'S_hi', 'mL', 'mS', 'n'])


def tstat(v):
    v = np.asarray(v, float); return float(v.mean() / (v.std(ddof=1) / math.sqrt(len(v)))) if len(v) > 2 and v.std() > 0 else 0.0


def allv():
    X, O, ci, t, yr, tr, te, tix, base = W.prep(); full = tr | te; R = {}
    for f in FE:
        for hold in HOR:
            for g in GR:
                D = series(X, O, t, full, f, hold, g)
                if len(D) < 60:
                    continue
                R[(f, +1, hold, g)] = pd.DataFrame({'t': D.t, 'r': D.L_hi + D.S_lo, 'L': D.L_hi, 'S': D.S_lo, 'mL': D.mL, 'mS': D.mS, 'n': D.n})
                R[(f, -1, hold, g)] = pd.DataFrame({'t': D.t, 'r': D.L_lo + D.S_hi, 'L': D.L_lo, 'S': D.S_hi, 'mL': D.mL, 'mS': D.mS, 'n': D.n})
    return R


def nm(k):
    f, d, hold, g = k
    return '%s: лонг %s / шорт %s, %s, кожні %d діб' % (S.FN[f], 'верхніх' if d > 0 else 'нижніх', 'нижніх' if d > 0 else 'верхніх', '20% монет' if g == 'q20' else 'по 10 монет', hold // 24)


def search():
    R = allv(); rows = []
    for k, D in R.items():
        tr = D[D.t < S.T_L - k[2]]; y0 = tr[tr.t < S.T_Y2]; y1 = tr[tr.t >= S.T_Y2]
        if len(y0) < 10 or len(y1) < 10:
            continue
        rows.append(dict(k=k, n=len(tr), m=tr.r.mean(), m0=y0.r.mean(), m1=y1.r.mean(), t=tstat(tr.r)))
    A = pd.DataFrame(rows); print('варіантів з даними: %d' % len(A))
    A['ok'] = (A.m >= A.k.map(lambda k: 0.005 if k[2] == 168 else 0.0025)) & (A.m0 > 0) & (A.m1 > 0) & (A.t >= 3)
    P = A[A.ok].sort_values('t', ascending=False); print('пройшли відбір на навчанні: %d' % len(P)); sel = []
    for r in P.itertuples():
        D = R[r.k]; D = D[D.t < S.T_L - r.k[2]].set_index('t').r; dup = False
        for q in sel:
            E = R[q]; E = E[E.t < S.T_L - q[2]].set_index('t').r; j = D.index.intersection(E.index)
            if len(j) > 30 and np.corrcoef(D[j], E[j])[0, 1] > 0.7:
                dup = True; break
        if not dup:
            sel.append(r.k)
        if len(sel) >= 10:
            break
    for k in sel:
        r = A[A.k == k].iloc[0]; print('  %-95s періодів %3d | за період %+.2f%% (роки %+.2f / %+.2f) | t %.1f' % (nm(k), r.n, r.m * 100, r.m0 * 100, r.m1 * 100, r.t))
    print('\nДовідка — 15 найкращих за t на навчанні без вимог:'); 
    for r in A.sort_values('t', ascending=False).head(15).itertuples():
        print('  %-95s %+.2f%% (%+.2f / %+.2f) t %.1f' % (nm(r.k), r.m * 100, r.m0 * 100, r.m1 * 100, r.t))
    pickle.dump(dict(R=R, sel=sel, A=A), open('/tmp/ws2/xs.pkl', 'wb'))


def test():
    P = pickle.load(open('/tmp/ws2/xs.pkl', 'rb')); R, sel = P['R'], P['sel']; npass = 0
    for k in sel:
        D = R[k]; te = D[D.t >= S.T_L]; mid = te.t.median(); h1, h2 = te.r[te.t < mid], te.r[te.t >= mid]; ok = te.r.mean() > 0 and tstat(te.r) >= 2 and h1.mean() > 0 and h2.mean() > 0; npass += ok
        eq = te.r.cumsum().values; dd = (np.maximum.accumulate(np.r_[0, eq]) - np.r_[0, eq]).max(); per_y = 365 * 24 / k[2]
        print('%s\n    ПЕРЕВІРКА: періодів %d | за період %+.2f%% (t %.1f) | половини %+.2f / %+.2f | плюсових періодів %.0f%% | найгірший %+.1f%% | просадка %.1f%% | за рік на $1+$1: %+.0f%% → %s'
              % (nm(k), len(te), te.r.mean() * 100, tstat(te.r), h1.mean() * 100, h2.mean() * 100, (te.r > 0).mean() * 100, te.r.min() * 100, dd * 100, te.r.mean() * per_y * 100, 'ЗАРАХОВАНО' if ok else 'ні'))
        print('    ноги на перевірці: лонг-нога %+.2f%% (ринок %+.2f%%, надлишок %+.2f) | шорт-нога %+.2f%% (ринок %+.2f%%, надлишок %+.2f) | монет у ранжуванні ~%d'
              % (te.L.mean() * 100, te.mL.mean() * 100, (te.L - te.mL).mean() * 100, te.S.mean() * 100, te.mS.mean() * 100, (te.S - te.mS).mean() * 100, te.n.mean()))
    print('\nзараховано %d із %d' % (npass, len(sel)))


if __name__ == '__main__':
    {'search': search, 'test': test}[sys.argv[1]]()
