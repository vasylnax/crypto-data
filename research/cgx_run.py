"""CGX, Перевірка 1 (HYPOTHESES.md 11.12.2026): нові ознаки CoinGecko як фільтри до L1 (0.40, CG3), CR, PS, LF, S1b. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/cgx_run.py [FEAT=/tmp/cgx/feat.pkl]"""
import os, sys, glob, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, l1a_run as A, ws2_search as W

BIN = ('meme', 'ai', 'depin', 'l1l2', 'defi', 'game')


def s1b():
    """Угоди v2/S1b (OI < $11 млн, одна лімітка +2%) із символом — та сама модель, що у final_run.py."""
    if os.path.exists('/tmp/cgx/s1b.pkl'):
        return pd.read_pickle('/tmp/cgx/s1b.pkl')
    import bth_lib as L
    src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'faith_run.py')).read(); g = {'L': L, 'np': np, 'pd': pd}; exec(src[src.index('STOP,TP'):src.index("SKIP=(")], g); sim = g['sim']
    SKIP = ('BTCUSDT', 'ETHUSDT', 'USDCUSDT', 'BTCDOMUSDT'); main0 = int(L.load('/tmp/bth_local/BTCUSDT.npz').index[0]); rows = []
    for yi, d in enumerate(('/tmp/bth_y3', '/tmp/bth_y2', '/tmp/bth_local')):
        for fn in sorted(glob.glob(d + '/*.npz')):
            sym = os.path.basename(fn)[:-4]
            if sym in SKIP:
                continue
            try:
                df = L.load(fn)
            except Exception:  # noqa: BLE001
                continue
            if len(df) < 24 * 40:
                continue
            F = L.feats(df); m = pd.Series((F.f <= -0.05) & (F.oi24 >= 0.15) & (F.r24 >= 0) & (F.f >= -0.15) & (F.qv24 > 3e6) & (df.oi * df.c < 1.1e7), index=F.index).fillna(False).values
            if m.any():
                rows += [(sym, x[0], x[1]) for x in sim(df, m, 'single') if not (yi == 1 and x[0] >= main0)]
    T = pd.DataFrame(rows, columns=['s', 't', 'r']); T.to_pickle('/tmp/cgx/s1b.pkl'); return T


def trades():
    names = np.array(S.all_names()); out = {}
    H = A.load(); E = A.ev_bot(H, A.mask(H, om=0.4)); out['L1 лонг (0.40)'] = pd.DataFrame({'s': names[E.ci.values], 't': E.t.values, 'r': E.o1.values}).dropna()
    X, O, ci, t, yr, tr, te, tix, base = W.prep(); full = tr | te
    ge = lambda f, th: np.nan_to_num(X[f], nan=-np.inf) >= th; le = lambda f, th: np.nan_to_num(X[f], nan=np.inf) <= th
    for lab, m, side, cur in (('CR шорт', ge('crowd', 2.873) & ge('loi', 7.1004), -1, (0.5, 0.5, 720)), ('PS шорт', ge('dtop24', 0.2069) & le('snet24', -0.04195) & ge('npump90', 3), -1, (0.5, 0.15, 336)),
                              ('LF лонг', le('loi', 6.5383) & le('lcap', 8.01) & ge('fsum168', 0.287), 1, (0.5, 1.0, 720))):
        idx = S.dedup_rows(ci, t, np.flatnonzero(full & m), 168); out[lab] = pd.DataFrame({'s': names[ci[idx]], 't': t[idx], 'r': O[side][idx, S.exit_index(side, *cur)].astype(float)})
    out['S1b шорт (v2)'] = s1b(); return out


def attach(T, FT, cols_c, cols_m):
    d = (T.t.values // 24).astype(int); R = {c: np.full(len(T), np.nan) for c in cols_c + cols_m}
    for s, ix in T.groupby('s').indices.items():
        F = FT['coin'].get(s)
        if F is None:
            continue
        for c in cols_c:
            if c in F:
                R[c][ix] = F[c].reindex(d[ix]).values
    for c in cols_m:
        R[c] = FT['mkt'][c].reindex(d).values
    return pd.DataFrame(R, index=T.index)


def tdiff(r, t, a, b):
    """Різниця середніх (група b − група a) і t із групуванням за тижнями."""
    u = np.zeros(len(r)); u[a] = -(r[a] - r[a].mean()) / a.sum(); u[b] = (r[b] - r[b].mean()) / b.sum(); wk = t // 168; U = pd.Series(u).groupby(wk).sum().values
    return (r[b].mean() - r[a].mean()) * 100, (r[b].mean() - r[a].mean()) / max(np.sqrt((U ** 2).sum()), 1e-12)


def check(TR, FT, cols_c, cols_m, title, nmin=30):
    print('\n' + title); hits = []; n = 0
    for lab, T in TR.items():
        T = T.reset_index(drop=True); Fx = attach(T, FT, cols_c, cols_m); r = T.r.values; t = T.t.values; te = t >= S.T_L
        print('\n%s: %d угод (навчання %d, останній рік %d), у середньому %+.2f%% / %+.2f%%' % (lab, len(T), (~te).sum(), te.sum(), r[~te].mean() * 100, r[te].mean() * 100))
        for c in cols_c + cols_m:
            x = Fx[c].values; ok = np.isfinite(x) & np.isfinite(r); n += 1
            if c in BIN:
                a = ok & (x == 0); b = ok & (x == 1); names_ = ('ні', 'так')
            else:
                if ok.sum() < 6 * nmin:
                    print('  %-7s мало даних (%d угод із значенням)' % (c, ok.sum())); continue
                q1, q2 = np.quantile(x[ok], [1 / 3, 2 / 3]); a = ok & (x <= q1); b = ok & (x >= q2); names_ = ('нижня третина (<= %.3g)' % q1, 'верхня (>= %.3g)' % q2)
            if min((a & ~te).sum(), (b & ~te).sum(), (a & te).sum(), (b & te).sum()) < nmin:
                print('  %-7s мало даних: навчання %d / %d, останній рік %d / %d' % (c, (a & ~te).sum(), (b & ~te).sum(), (a & te).sum(), (b & te).sum())); continue
            d1 = (r[b & ~te].mean() - r[a & ~te].mean()) * 100; d2 = (r[b & te].mean() - r[a & te].mean()) * 100; d, tt = tdiff(r, t, a, b); hit = (d1 * d2 > 0) and abs(tt) >= 3
            print('  %-7s %s: %+.2f%% / %+.2f%% (n %d / %d) | %s: %+.2f%% / %+.2f%% (n %d / %d) | різниця %+.2f / %+.2f в.п., разом %+.2f (t %.1f)%s' % (
                c, names_[0], r[a & ~te].mean() * 100, r[a & te].mean() * 100, (a & ~te).sum(), (a & te).sum(), names_[1], r[b & ~te].mean() * 100, r[b & te].mean() * 100, (b & ~te).sum(), (b & te).sum(), d1, d2, d, tt, '  ← ЗАРАХОВАНО' if hit else ''))
            if hit:
                hits.append((lab, c))
    print('\nПорівнянь: %d. Зараховано: %s' % (n, '; '.join('%s — %s' % h for h in hits) or 'немає')); return hits


if __name__ == '__main__':
    assert S.CG3
    FT = pd.read_pickle(os.environ.get('FEAT', '/tmp/cgx/feat.pkl')); TR = trades()
    check(TR, FT, ['fdom', 'dexsh', 'dexchg', 'hold30', 'vol_mc'] + list(BIN), ['krsh', 'fng', 'dfng'], 'CGX, Перевірка 1: навчання (до 01.11.2025) / останній рік; різниця = верхня третина − нижня (для категорій: «так» − «ні»)')
