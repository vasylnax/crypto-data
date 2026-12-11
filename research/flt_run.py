"""DIL, друга частина (HYPOTHESES.md 11.12.2026): частка монет в обігу від максимальної емісії (монети в обігу CG3 / нинішня максимальна емісія зі знімка bt-cgsnap) як фільтр. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/flt_run.py"""
import os, sys, gzip, json, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, cgx_run as G

if __name__ == '__main__':
    assert S.CG3
    SN = json.load(gzip.open('/tmp/cgsnap/last.json.gz', 'rt'))['sup']; H = json.load(gzip.open('/tmp/cgx/cg3_hist.json.gz', 'rt')); SUP = S.supply_hist(); out = {}
    for s, v in SN.items():
        mx = v[4] or v[3]                                                   # максимальна емісія; якщо не задана — загальна
        if not mx or s not in SUP or s not in H:
            continue
        sv = SUP[s] * H[s]['mult']; sv = sv.reindex(range(int(sv.index.min()), int(sv.index.max()) + 2)).ffill(limit=5).shift(1)
        out[s] = pd.DataFrame({'float': (sv / mx).clip(upper=1.2)}).astype(np.float32)
    FT = {'coin': out, 'mkt': pd.DataFrame(index=range(19631, 20800))}; print('монет із часткою в обігу:', len(out), '| медіана зараз %.2f' % np.median([float(x['float'].dropna().iloc[-1]) for x in out.values() if x['float'].notna().any()]))
    G.check(G.trades(), FT, ['float'], [], 'Частка монет в обігу від максимальної емісії: навчання / останній рік; різниця = верхня третина − нижня')
