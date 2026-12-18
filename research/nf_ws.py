"""NF-2 (HYPOTHESES.md 11.12.2026): пошук WS2, де хоча б одна умова — нова похідна ознака з nf_build.py; лише одиночні умови й пари.
ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/nf_ws.py search|test"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np
import st_lib as S, ws2_search as W, nf_build as NB, nf2_build as N2, at_build as AT, cz_build as CZ, hold_build as HB, wal_build as WL, wk_build as WK, nam_build as NAMB

SET = os.environ.get('NF_SET', 'nf')


def add_nf(X, ci, t):
    for fn, NM in (('nf', NB.NFN),) + ((('nf2', N2.NFN),) if SET == 'nf2' else ()) + ((('at', AT.NFN),) if SET == 'at' else ()) + ((('cz', CZ.NFN),) if SET == 'cz' else ()) + ((('hold', HB.NFN),) if SET == 'hold' else ()) + ((('hold2', HB.NFN),) if SET == 'hold2' else ()) + ((('wal', WL.NFN),) if SET == 'wal' else ()) + ((('wk', WK.NFN),) if SET == 'wk' else ()) + ((('nam', NAMB.NFN),) if SET == 'nam' else ()):
        Z = np.load(W.OUT + '/%s.npz' % fn)
        for f in NM:
            X[f] = Z[f]
            if f not in S.FEAT:
                S.FEAT.append(f); S.FN[f] = NM[f]


if __name__ == '__main__':
    assert S.CG3
    W.NEW = list({'nf': NB.NFN, 'nf2': N2.NFN, 'at': AT.NFN, 'cz': CZ.NFN, 'hold': HB.NFN, 'hold2': HB.NFN, 'wal': WL.NFN, 'wk': WK.NFN, 'nam': NAMB.NFN}[SET]); W.add_new = add_nf; W.SEL = SET; W.BEAM = 0
    {'search': W.search, 'test': W.test}[sys.argv[1]]()
