"""RR / WS2 (HYPOTHESES.md 11.12.2026): зшита панель. python3 research/ws2_build.py ctx | python3 research/ws2_build.py build <shard> <nshards>
Вихід /tmp/ws2: ctx.pkl; p<shard>.npz — входи кожні 6 год (ознаки + куби виходів лонг/шорт); h<shard>.npz — годинні кандидати L1 (OI/кап >= 0.1) і база «лонг будь-чого» по годинах."""
import os, sys, time; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
import st_lib as S

OUT = os.environ.get('WS2_OUT', '/tmp/ws2'); os.makedirs(OUT, exist_ok=True)
H_ST, H_TP, H_HOLD, EMPTY = np.array([0.30]), np.array([1.0, 2.0]), np.array([336, 720]), np.empty(0)     # годинні виходи L1: 30/100/14, 30/100/30, 30/200/14, 30/200/30
HCOLS = ['om', 'lo90b', 'maxpump90', 'lr', 'up10', 'dn10', 'f', 'r24', 'r168', 'dhi180', 'toppos', 'crowd', 'loi', 'lqv', 'btc24', 'mkt24', 'fsum168', 'vol168', 'npump90', 'oi24', 'oi168', 'lcap']


def ctx():
    names = S.all_names(); t0 = time.time(); C = S.market_ctx(names); C.to_pickle(OUT + '/ctx.pkl'); print('ctx', C.shape, round(time.time() - t0), 'с')


def build(shard, nsh):
    names = S.all_names(); C = pd.read_pickle(OUT + '/ctx.pkl'); SUP = S.supply_hist(); T0 = int(C.index[0]); NT = len(C)
    print('монет', len(names), 'з капіталізацією', len(set(names) & set(SUP)), flush=True)
    X = {k: [] for k in S.FEAT + ['caph', 'tail']}; M = []; OL = []; OS = []
    HX = {k: [] for k in HCOLS + ['caph', 'tail', 'left']}; HM = []; HO = []
    bs_all = np.zeros((NT, 4)); bn_all = np.zeros((NT, 4)); bs_cap = np.zeros((NT, 4)); bn_cap = np.zeros((NT, 4)); t0 = time.time()
    for ci, s in enumerate(names):
        if ci % nsh != shard:
            continue
        df = S.load_st(s)
        if df is None or df.c.notna().sum() < 24 * 14:
            continue
        F = S.feats(df, C, SUP.get(s)); t = df.index.values; qv = F.qv24.values; c = df.c.values
        lastc = int(t[np.flatnonzero(np.isfinite(c))[-1]]); tail = lastc < T0 + NT - 1 - 48; df = df.loc[:lastc]; F = F.loc[:lastc]; t = df.index.values; qv = F.qv24.values; c = df.c.values
        ok = (qv >= 3e6) & np.isfinite(c)
        rows = np.flatnonzero(ok & (t % 6 == 0))
        if len(rows):
            OL.append(S.run_cube(df, rows, 1, tail)); OS.append(S.run_cube(df, rows, -1, tail))
            for k in S.FEAT + ['caph']:
                X[k].append(F[k].values[rows].astype(np.float32))
            X['tail'].append(np.full(len(rows), tail, np.float32))
            M.append(np.column_stack([np.full(len(rows), ci, np.int32), t[rows].astype(np.int32)]))
        rh = np.flatnonzero(ok)
        if len(rh):
            h, l, cc = (df[k].values.astype(np.float64) for k in ('h', 'l', 'c')); P = np.cumsum(df.fr.values.astype(np.float64))
            O = S.cube(h, l, cc, P, rh.astype(np.int64), 1, H_ST, H_TP, H_HOLD, EMPTY, EMPTY.astype(np.int64), S.COST, S.SLIP, tail)
            g = t[rh] - T0; v = np.isfinite(O); inb = (g >= 0) & (g < NT); om = F.om.values[rh]
            for e in range(4):
                m = v[:, e] & inb
                np.add.at(bs_all[:, e], g[m], O[m, e]); np.add.at(bn_all[:, e], g[m], 1)
                m2 = m & np.isfinite(om)
                np.add.at(bs_cap[:, e], g[m2], O[m2, e]); np.add.at(bn_cap[:, e], g[m2], 1)
            cand = np.nan_to_num(om) >= 0.10
            if cand.any():
                r2 = rh[cand]
                for k in HCOLS + ['caph']:
                    HX[k].append(F[k].values[r2].astype(np.float32))
                HX['tail'].append(np.full(len(r2), tail, np.float32)); HX['left'].append((len(df) - 1 - r2).astype(np.float32))
                HM.append(np.column_stack([np.full(len(r2), ci, np.int32), t[r2].astype(np.int32)])); HO.append(O[cand])
        if ci % 50 == shard:
            print(ci, s, sum(len(x) for x in M), sum(len(x) for x in HM), round(time.time() - t0), 'с', flush=True)
    np.savez(OUT + '/p%d.npz' % shard, M=np.concatenate(M), OL=np.concatenate(OL), OS=np.concatenate(OS), **{k: np.concatenate(v) for k, v in X.items()})
    np.savez(OUT + '/h%d.npz' % shard, M=np.concatenate(HM), O=np.concatenate(HO), bs_all=bs_all, bn_all=bn_all, bs_cap=bs_cap, bn_cap=bn_cap, T0=T0,
             **{k: np.concatenate(v) for k, v in HX.items()})
    print('готово', shard, sum(len(x) for x in M), sum(len(x) for x in HM), round(time.time() - t0), 'с', flush=True)


if __name__ == '__main__':
    if sys.argv[1] == 'ctx':
        ctx()
    else:
        build(int(sys.argv[2]), int(sys.argv[3]))
