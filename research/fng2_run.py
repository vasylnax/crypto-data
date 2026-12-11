"""FNG2 (HYPOTHESES.md 11.12.2026): індекс страху/жадібності alternative.me як фільтр до L1 (0.40), CR, PS, LF, S1b. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/fng2_run.py"""
import os, sys, json, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, cgx_run as G

if __name__ == '__main__':
    assert S.CG3
    f = pd.Series({int(a): float(b) for a, b in json.load(open('/tmp/fng/fng.json'))}).sort_index(); f = f.reindex(range(int(f.index.min()), int(f.index.max()) + 2)).ffill(limit=3).shift(1)
    mkt = pd.DataFrame({'fng': f, 'fng_d7': f - f.shift(7), 'fng_d30': f - f.shift(30)}); TR = G.trades()
    hits = G.check(TR, {'coin': {}, 'mkt': mkt}, [], ['fng', 'fng_d7', 'fng_d30'], 'FNG2: індекс страху/жадібності (рівень, зміна за 7 і 30 діб): навчання / останній рік; різниця = верхня третина − нижня')
    print('\nЗони проти середини (26–74): на угоду, навчання / останній рік')
    for lab, T in TR.items():
        T = T.reset_index(drop=True); x = mkt.fng.reindex((T.t.values // 24).astype(int)).values; r = T.r.values; t = T.t.values; te = t >= S.T_L; mid = (x > 25) & (x < 75); o = '  %-16s середина %+6.2f / %+6.2f%% (n %d / %d)' % (lab[:16], r[mid & ~te].mean() * 100, r[mid & te].mean() * 100, (mid & ~te).sum(), (mid & te).sum())
        for nm, z in (('страх <= 25', x <= 25), ('жадібність >= 75', x >= 75)):
            if min((z & ~te).sum(), (z & te).sum(), (mid & ~te).sum(), (mid & te).sum()) < 30:
                o += ' | %s: мало (n %d / %d)' % (nm, (z & ~te).sum(), (z & te).sum()); continue
            d1 = (r[z & ~te].mean() - r[mid & ~te].mean()) * 100; d2 = (r[z & te].mean() - r[mid & te].mean()) * 100; _, tt = G.tdiff(r, t, mid, z); hit = d1 * d2 > 0 and abs(tt) >= 3
            o += ' | %s: %+6.2f / %+6.2f%% (n %d / %d), різниця %+.1f / %+.1f, t %+.1f%s' % (nm, r[z & ~te].mean() * 100, r[z & te].mean() * 100, (z & ~te).sum(), (z & te).sum(), d1, d2, tt, ' ← ЗАРАХОВАНО' if hit else '')
        print(o)
    now = f.dropna(); print('\nіндекс зараз: %d; за останній рік: медіана %d, частка днів у страху (<= 25) %.0f%%, у жадібності (>= 75) %.0f%%; за 11.2023–10.2025: медіана %d, страх %.0f%%, жадібність %.0f%%' % (
        now.iloc[-1], now.iloc[-365:].median(), (now.iloc[-365:] <= 25).mean() * 100, (now.iloc[-365:] >= 75).mean() * 100, now.loc[19662:20392].median(), (now.loc[19662:20392] <= 25).mean() * 100, (now.loc[19662:20392] >= 75).mean() * 100))
