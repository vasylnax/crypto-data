"""PUB (HYPOTHESES.md 11.12.2026): годинні матриці «монети × години» для TF і PT. ST_SUP=cg3 python3 research/hm_build.py → /tmp/ws3/hm.npz"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np
import st_lib as S

if __name__ == '__main__':
    assert S.CG3
    names = S.all_names(); D = []; t0 = 10 ** 9; t1 = 0
    for s in names:
        df = S.load_st(s); ix = df.index.values.astype(np.int64); t0 = min(t0, int(ix[0])); t1 = max(t1, int(ix[-1])); D.append((ix, df.h.values, df.l.values, df.c.values, df.qv.values, df.fr.values))
    n = t1 - t0 + 1; M = {k: np.full((len(names), n), np.nan, np.float32) for k in 'hlcqf'}
    for i, (ix, h, l, c, q, f) in enumerate(D):
        j = ix - t0
        for k, v in zip('hlcqf', (h, l, c, q, f)):
            M[k][i, j] = v
    np.savez('/tmp/ws3/hm.npz', t0=np.int64(t0), **M); print('монет %d, годин %d (%.0f діб)' % (len(names), n, n / 24))
