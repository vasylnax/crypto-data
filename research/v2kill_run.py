"""V2KILL (HYPOTHESES.md 24.12.2026): чи бували в моделі v2 смуги, як наживо, і що дає правило бота «останні 30 угод < −0.5%».
ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/v2kill_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, rob_run as RB

U = 1000.0


def main():
    C = RB.cands(); RB.CFG['v2'] = dict(RB.CFG['v2'], usd=U, slots=8); T, _ = RB.run(C, ('v2',), (), 0); T = T.sort_values('tx').reset_index(drop=True); r = T.r.values * 100; n = len(r)
    yrs = (T.t.max() - T.t.min()) / 8760; print('угод v2 у моделі %d за %.1f року (%.0f на рік); на угоду %+.2f%% (σ %.1f%%), у плюсі %.0f%%; разом %+.0f$' % (n, yrs, n / yrs, r.mean(), r.std(), 100 * (r > 0).mean(), U * r.sum() / 100))
    m30 = pd.Series(r).rolling(30).mean().values; below = m30 < -0.5; ep = [i for i in range(30, n) if below[i] and not below[i - 1]]
    print('(1) ковзне середнє 30 угод нижче −0.5%%: %.0f%% усіх моментів; епізодів (нових перетинів) %d за %.1f року; найнижче середнє 30 угод %.2f%%; нижче −1.1%% — %.0f%% моментів' % (100 * np.nanmean(below[29:]), len(ep), yrs, np.nanmin(m30), 100 * np.nanmean(m30[29:] < -1.1)))
    a30 = [r[i + 1:i + 31].mean() for i in ep if i + 31 <= n]; a60 = [r[i + 1:i + 61].mean() for i in ep if i + 61 <= n]
    print('(2) після перетину: наступні 30 угод у середньому %+.2f%% (у плюсі %d із %d епізодів), наступні 60 — %+.2f%% (у плюсі %d із %d); звичайне середнє %+.2f%%' % (np.mean(a30), sum(x > 0 for x in a30), len(a30), np.mean(a60), sum(x > 0 for x in a60), len(a60), r.mean()))
    l14 = pd.Series((r < 0).astype(float)).rolling(14).sum().values; c = np.cumsum(r) * U / 100; dd = np.maximum.accumulate(c) - c
    e12 = [i for i in range(14, n) if l14[i] >= 12 and not l14[i - 1] >= 12]; d8 = [i for i in range(1, n) if dd[i] >= 800 and dd[i - 1] < 800]
    print('(3) «12+ мінусів із 14 поспіль»: епізодів %d; просадка >= $800: епізодів %d, найгірша просадка моделі $%.0f; у просадці >= $800 модель була %.0f%% часу' % (len(e12), len(d8), dd.max(), 100 * (dd >= 800).mean()))
    # (4) правило бота в моделі
    def rule(mode):
        on = True; got = []; hist = []
        for i in range(n):
            hist.append(r[i])                                   # паперове середнє ведеться завжди
            if on:
                got.append((T.t.values[i], r[i]))
                real = [x for _, x in got][-30:]
                if len(real) >= 30 and np.mean(real) < -0.5: on = False
            elif mode == 'back' and len(hist) >= 30 and np.mean(hist[-30:]) > 0:
                on = True; got = got[:]                          # увімкнути назад; лік останніх 30 живих триває з наявних
                real = []
                # після повернення вимога «30 живих» рахується заново
                got_new_start = len(got)
        return got
    def summ(g, nm):
        t = np.array([x[0] for x in g]); v = np.array([x[1] for x in g]) * U / 100
        y = [v[(t >= lo) & (t < hi)].sum() for lo, hi in ((0, S.T_Y2), (S.T_Y2, S.T_L), (S.T_L, 10 ** 9))]
        print('    %-46s угод %4d | %+6.0f$ | роки %+6.0f / %+6.0f / %+6.0f' % (nm, len(g), v.sum(), y[0], y[1], y[2]))
    print('(4) правило бота в моделі:'); summ([(T.t.values[i], r[i]) for i in range(n)], 'не вимикати'); g = rule('off'); summ(g, 'вимкнути назавжди при першому спрацюванні'); print('       перше спрацювання — на угоді №%d із %d' % (len(g), n))
    # варіант «назад, коли паперове середнє 30 угод > 0» — простий облік
    on = True; g2 = []; live = []
    for i in range(n):
        if on:
            g2.append((T.t.values[i], r[i])); live.append(r[i])
            if len(live) >= 30 and np.mean(live[-30:]) < -0.5: on = False
        elif i >= 30 and r[i - 29:i + 1].mean() > 0:
            on = True; live = []
    summ(g2, 'вимкнути; назад, коли паперове середнє 30 угод > 0'); print('       пропущено угод: %d' % (n - len(g2)))
    lv = np.array([float(x) for x in os.environ.get('LIVE', '').split(',') if x]) if os.environ.get('LIVE') else None
    if lv is not None and len(lv):
        se = r.std() / np.sqrt(len(lv)); print('(5) наживо %d угод: середнє %+.2f%% проти моделі %+.2f%%; різниця %.2f в.п. = %.1f похибки; частка вікон по %d угод у моделі із середнім <= живого: %.1f%%' % (len(lv), lv.mean(), r.mean(), lv.mean() - r.mean(), (lv.mean() - r.mean()) / se, len(lv), 100 * np.mean(pd.Series(r).rolling(len(lv)).mean().dropna().values <= lv.mean())))


if __name__ == '__main__':
    main()
