"""Обвал → великий відскок → шорт, коли відскок не втримався (уточнена гіпотеза користувача). Постановка — HYPOTHESES.md (09.12.2026)."""
import os, sys, glob, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd, crowd_run as C; warnings.filterwarnings('ignore')


def events(D):
    c, h, l, qv = D.c.values, D.h.values, D.l.values, D.qv.values; sh = (D.crowd / (1 + D.crowd)).values
    hi14 = pd.Series(h).rolling(336, min_periods=200).max().values; out = []; state = 0; L = B = t0 = None; rest = -1
    for i in range(336, len(c) - 2):
        if not np.isfinite(c[i]) or i < rest:
            continue
        if state == 0:
            if np.isfinite(hi14[i]) and c[i] <= 0.5 * hi14[i]:
                state, L, t0 = 1, l[i], i
        elif state == 1:
            L = min(L, l[i])
            if i - t0 > 720:
                state = 0
            elif h[i] >= 1.6 * L and l[i] > L:
                state, B = 2, h[i]
        else:
            B = max(B, h[i])
            if i - t0 > 1080:
                state = 0
            elif c[i] <= 0.75 * B:
                if np.nansum(qv[i - 23:i + 1]) >= 5e6:
                    out.append((i + 1, float(np.nanmean(sh[i - 23:i + 1])), B / L - 1, c[i] / hi14[t0] - 1))
                state = 0; rest = i + 168
    return out


def main():
    syms = sorted({os.path.basename(f)[:-4] for d in C.DIRS for f in glob.glob(d + '/*USDT.npz')}); rows = []
    for s in syms:
        try:
            D = C.series(s)
        except Exception:  # noqa: BLE001
            continue
        for i, share, bounce, dd in events(D):
            rows.append((s, int(D.index[i]), share, bounce, dd, C.short(D, i, 0.15, 0.30, 168)[0], C.short(D, i, 0.08, 0.12, 72)[0]))
    N = pd.DataFrame(rows, columns=['s', 't', 'share', 'bounce', 'dd', 'a', 'b']); R = lambda q, col: list(zip(N[q][col], N[q].t))
    print('подій усього %d на %d монетах' % (len(N), N.s.nunique()))
    print('ОСНОВНИЙ ТЕСТ. Зарахування CR2-A: середнє >= +1.5%, t >= 2.5, плюс в обох половинах')
    q = N.share >= 0.65; print(C.line('CR2-A відскок не втримався + лонгів >= 65%: 15/30/7 діб', R(q, 'a'))); print(C.line('CR2-B те саме, 8/12/72 год', R(q, 'b')))
    print('ОПИСОВО'); print(C.line('лонгів >= 70% (15/30/7 діб)', R(N.share >= 0.70, 'a'))); print(C.line('КОНТРОЛЬ: лонгів < 60% (15/30/7 діб)', R(N.share < 0.60, 'a')))
    print(C.line('усі події без умови про натовп (15/30/7 діб)', R(N.share > -1, 'a'))); print(C.line('усі події, 8/12/72 год', R(N.share > -1, 'b')))
    print(C.line('лонгів >= 65% і відскок був >= 100%', R(q & (N.bounce >= 1.0), 'a')))
    print(N[N.s.isin(['AIAUSDT', 'EVAAUSDT', 'MYXUSDT'])].assign(day=lambda x: pd.to_datetime(x.t, unit='h').dt.strftime('%Y-%m-%d %H')).round(3)[['s', 'day', 'share', 'bounce', 'a', 'b']].to_string(index=False))


if __name__ == '__main__':
    main()
