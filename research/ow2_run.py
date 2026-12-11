"""OW, зворотний погляд із базою: частка годин, після яких за 72 год ціна (закриття) вище на 50%+, за умовами перед цим. ST_SUP=cg3 python3 research/ow2_run.py"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
import st_lib as S

if __name__ == '__main__':
    SUP = S.supply_hist(); R = []
    for s in S.all_names():
        df = S.load_st(s); df = df.loc[:df.c.last_valid_index()]
        if len(df) < 1500:
            continue
        c = df.c; oi = df.oi.where(df.oi > 0); g = df.index.values; sup = SUP.get(s)
        cap = pd.Series(sup.reindex(g // 24 - 1).ffill(limit=3).values, index=df.index) * c if sup is not None and len(sup) else pd.Series(np.nan, index=df.index)
        D = pd.DataFrame({'t': g, 'pump': (c.shift(-72) / c - 1 >= .5), 'ok': (c.shift(-72) > 0) & (oi > 0), 'oiusd': oi * c, 'doi72': oi / oi.shift(72) - 1, 'fund7': df.fr.fillna(0).rolling(168, min_periods=100).sum() * 100, 'cap': cap,
                          'near': c <= 1.15 * df.l.where(df.l > 0).rolling(720, min_periods=576).min(), 'wash': oi <= .7 * oi.rolling(720, min_periods=576).max(), 'crowd': df.crowd})
        R.append(D[D.ok & (D.t % 6 == 0)].iloc[120:])
    A = pd.concat(R); A['te'] = A.t >= S.T_L; base = A.pump.mean()
    print('монето-годин (кожна 6-та): %d; частка з ростом +50%% за 72 год: %.2f%% (навчання %.2f%%, останній рік %.2f%%)' % (len(A), base * 100, A[~A.te].pump.mean() * 100, A[A.te].pump.mean() * 100))
    def row(lab, m):
        g = A[m]; print('  %-62s частка годин %5.1f%% | сплеск далі: %.2f%% (у %.1f раза частіше; навчання %.2f%%, останній рік %.2f%%)' % (lab, m.mean() * 100, g.pump.mean() * 100, g.pump.mean() / base, g[~g.te].pump.mean() * 100, g[g.te].pump.mean() * 100))
    small = A.oiusd <= 3.454e6; flat = A.doi72.abs() <= .05; grow = A.doi72 >= .20; fund = A.fund7 >= .287; capm = A.cap <= 102.3e6
    row('OI не змінювався за 72 год (±5%)', flat); row('OI виріс за 72 год на 20%+', grow); row('OI впав за 72 год на 10%+', A.doi72 <= -.10)
    row('OI малий (<= $3.45 млн)', small); row('OI великий (>= $12 млн)', A.oiusd >= 12e6); row('капіталізація <= $102 млн', capm)
    row('ціна біля мінімуму 30 діб', A.near); row('OI вимито на 30%+ від максимуму 30 діб', A.wash); row('біля мінімуму + OI вимито', A.near & A.wash)
    row('фандинг за 7 діб >= 0.287%', fund); row('малий OI + OI не змінювався', small & flat); row('малий OI + підвищений фандинг', small & fund)
    row('умова LF (малий OI + мала кап. + підвищений фандинг)', small & fund & capm); row('умова LF + OI не змінювався', small & fund & capm & flat); row('умова LF + біля мінімуму 30 діб', small & fund & capm & A.near)
    row('натовп у лонгах (лонг/шорт рахунків >= 3)', A.crowd >= 3); row('умова LF + натовп у лонгах', small & fund & capm & (A.crowd >= 3))
