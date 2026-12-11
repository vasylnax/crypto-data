"""LH (HYPOTHESES.md 11.12.2026): виходи довгих угод для рядків панелі WS2 о 00:00 UTC. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/lh_build.py → /tmp/ws3/lh.npz"""
import os, sys, time; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import st_lib as S, ws2_search as W

L_ST = np.array([0.30, 0.50, 0.70, 1e9]); L_TP = np.array([1.0, 2.0, 3.0, 5.0, 1e9]); S_ST = np.array([0.30, 0.50, 1.00]); S_TP = np.array([0.30, 0.50, 0.70, 1e9]); HOLDS = np.array([720, 1440, 2160]); EMPTY = np.empty(0)

if __name__ == '__main__':
    assert S.CG3
    X, OL, OS, ci, t = W.load(); del OL, OS; keep = np.flatnonzero(t % 24 == 0); ci, t = ci[keep], t[keep]; names = S.all_names(); t0 = time.time()
    RL = np.full((len(keep), len(L_ST) * len(L_TP) * len(HOLDS)), np.nan, np.float32); RS = np.full((len(keep), len(S_ST) * len(S_TP) * len(HOLDS)), np.nan, np.float32)
    st = np.flatnonzero(np.r_[True, ci[1:] != ci[:-1]]); en = np.r_[st[1:], len(ci)]
    for a, b in zip(st, en):
        df = S.load_st(names[ci[a]]); df = df.loc[:df.c.last_valid_index()]; tail = bool(X['tail'][keep[a]] > 0); rows = (t[a:b] - int(df.index[0])).astype(np.int64)
        h, l, c = (df[k].values.astype(np.float64) for k in ('h', 'l', 'c')); P = np.cumsum(np.nan_to_num(df.fr.values.astype(np.float64)))
        RL[a:b] = S.cube(h, l, c, P, rows, 1, L_ST, L_TP, HOLDS, EMPTY, EMPTY.astype(np.int64), S.COST, S.SLIP, tail)
        RS[a:b] = S.cube(h, l, c, P, rows, -1, S_ST, S_TP, HOLDS, EMPTY, EMPTY.astype(np.int64), S.COST, S.SLIP, tail)
    np.savez(os.environ.get('WS2_OUT', '/tmp/ws3') + '/lh.npz', keep=keep, RL=RL, RS=RS)
    print('рядків %d, монет %d, %d с; частка з повним строком 30/60/90 діб (лонг): %s' % (len(keep), len(st), time.time() - t0, [round(float(np.isfinite(RL[:, k]).mean()), 3) for k in range(3)]))
    for nm, R, ST, TP in (('лонг', RL, L_ST, L_TP), ('шорт', RS, S_ST, S_TP)):
        print(nm, '— «будь-яка монета», середнє по всіх рядках:')
        for a in range(len(ST)):
            print('   стоп %-4s' % ('%d%%' % (ST[a] * 100) if ST[a] < 1e6 else 'нема'), ' | '.join('тейк %-4s %s' % ('%d%%' % (TP[b] * 100) if TP[b] < 1e6 else 'нема', '/'.join('%+5.1f' % (np.nanmean(R[:, (a * len(TP) + b) * 3 + hi]) * 100) for hi in range(3))) for b in range(len(TP))))
