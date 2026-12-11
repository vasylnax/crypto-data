"""NF-2 (HYPOTHESES.md 11.12.2026): пошук WS2, де хоча б одна умова — нова похідна ознака з nf_build.py; лише одиночні умови й пари.
ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/nf_ws.py search|test"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np
import st_lib as S, ws2_search as W, nf_build as NB


def add_nf(X, ci, t):
    Z = np.load(W.OUT + '/nf.npz')
    for f in NB.NFN:
        X[f] = Z[f]
        if f not in S.FEAT:
            S.FEAT.append(f); S.FN[f] = NB.NFN[f]


if __name__ == '__main__':
    assert S.CG3
    W.NEW = list(NB.NFN); W.add_new = add_nf; W.SEL = 'nf'; W.BEAM = 0
    {'search': W.search, 'test': W.test}[sys.argv[1]]()
