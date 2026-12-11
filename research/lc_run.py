"""LC, Перевірка 1 (HYPOTHESES.md 11.12.2026): ознаки LunarCrush як фільтри до L1 (0.40, CG3), CR, PS, LF, S1b. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/lc_run.py"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pandas as pd
import st_lib as S, cgx_run as G, lc_feat as LF

if __name__ == '__main__':
    assert S.CG3
    FT = pd.read_pickle('/tmp/lc/feat.pkl'); TR = G.trades()
    for lab, T in TR.items():
        print('%s: угод на монетах із даними LunarCrush — %d із %d' % (lab, T.s.isin(FT['coin']).sum(), len(T)))
    G.check(TR, FT, LF.COLS, [], 'LC, Перевірка 1: навчання (до 01.11.2025) / останній рік; різниця = верхня третина − нижня')
