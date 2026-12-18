"""WK, контроль (додано ПІСЛЯ результату пошуку, 18.12.2026): чи ознака тижневої динаміки працює всередині BNB Chain, чи пошук просто знайшов «монета з BNB Chain».
Для кожного зарахованого правила: ті самі умови без тижневої ознаки на рядках BNB Chain — з ознакою проти без неї (той самий вихід), навчання й останній рік.
ST_SUP=cg3 WS2_OUT=/tmp/ws3 NF_SET=wk python3 research/wk_ctl.py"""
import os, sys, pickle, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, ws2_search as W, wk_build as WK

if __name__ == '__main__':
    assert S.CG3
    SET = os.environ.get('CTL_SET', 'wk'); FN = {'wk': list(WK.NFN), 'hold2': ['top10', 'top1', 'cex', 'd_cex', 'd_whale', 'newbig', 'nh_g', 'locked'], 'wal': ['ser_n', 'ser_sh', 'ser_new', 'ser_d', 'rep', 'rep_new'], 'nam': ['bin_sh', 'd_bin', 'd_oth', 'fund_sh', 'fund_d', 'fund_new'], 'act': ['tx_r', 'ut_r', 'turn7', 'xnet7', 'xnet30', 'xin_sh7', 'big7', 'uf_ut7']}[SET]
    P = pickle.load(open('/tmp/ws3/%s.pkl' % SET, 'rb')); T = pickle.load(open('/tmp/ws3/%s_test.pkl' % SET, 'rb')); C = P['C']
    W.NEW = []; X, O, ci, t, yr, tr, te, tix, base = W.prep(); Z = np.load('/tmp/ws3/%s.npz' % SET); src = [np.load('/tmp/ws3/%s.npz' % k) for k in ('nf', 'nf2')]
    bsc = np.isfinite(Z['d_cex7']) if SET == 'wk' else (Z['net'] > 0) if 'net' in Z.files else np.isfinite(Z[FN[0]])                 # рядки, де ознака взагалі відома (той самий набір монет)
    def col(f):
        if f in X:
            return X[f]
        if f in Z.files:
            return Z[f]
        for z in src:
            if f in z.files:
                return z[f]
        raise KeyError(f)
    def cond(f, op, th):
        x = col(f); return (np.nan_to_num(x, nan=np.inf) <= th) if op == '<=' else (np.nan_to_num(x, nan=-np.inf) >= th)
    wkt = lambda idx: pd.Series(t[idx] // 168)
    def cmp(m1, m0, side, e, per):
        out = []
        for m in (m1, m0):
            idx = S.dedup_rows(ci, t, np.flatnonzero(m & per), 168); out.append((idx, O[side][idx, e].astype(float)))
        (i1, v1), (i0, v0) = out
        if len(v1) < 20 or len(v0) < 20:
            return len(v1), len(v0), np.nan, np.nan, np.nan
        a = pd.Series(v1).groupby(wkt(i1).values).mean(); b = pd.Series(v0).groupby(wkt(i0).values).mean(); d = (a - b).dropna()
        tt = d.mean() / (d.std(ddof=1) / np.sqrt(len(d))) if len(d) >= 8 and d.std(ddof=1) > 0 else np.nan
        return len(v1), len(v0), v1.mean() * 100, v0.mean() * 100, tt
    print('набір %s: рядків, де ознака відома: %d; із них останній рік %d' % (SET, bsc.sum(), (bsc & te).sum()))
    for o in T:
        if not o['ok']:
            continue
        side, e = o['side'], o['e']; rule = [C[a] for a in o['rule']]; wk = [r for r in rule if r[0] in FN]; oth = [r for r in rule if r[0] not in FN]
        mo = bsc.copy()
        for r in oth:
            mo &= cond(*r)
        mw = np.ones(len(t), bool)
        for r in wk:
            mw &= cond(*r)
        print('%2d. %s | %s | %s' % (o['Index'] + 1, 'ЛОНГ' if side > 0 else 'ШОРТ', ' & '.join('%s %s %.4g' % r for r in rule), S.exit_names(side)[e]))
        for lab, per in (('навчання', tr), ('останній рік', te)):
            n1, n0, a, b, tt = cmp(mo & mw, mo & ~mw, side, e, per); nb1, nb0, ab, bb, tb = cmp(bsc & mw, bsc & ~mw, side, e, per)
            print('      %-12s з іншою умовою: з ознакою n %4d %+6.2f%% | без ознаки n %4d %+6.2f%% | t різниці %+.1f   ||   лише ознака, усі рядки з даними: %+6.2f%% (n %d) проти %+6.2f%% (n %d), t %+.1f' % (lab, n1, a, n0, b, tt, ab, nb1, bb, nb0, tb))
