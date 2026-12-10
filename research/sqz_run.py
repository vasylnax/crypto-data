"""SQZ (HYPOTHESES.md 10.12.2026): чи «скачки в обидва боки» по секундах позначають вершину сквізу. Дані: /tmp/sqz (гілка bt-sqz)."""
import glob, os, sys, pickle; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import numpy as np, pandas as pd
from numba import njit
import bth_lib as L
from search_run import DIRS

TD = os.environ.get('SQZ_DIR', '/tmp/sqz')
EXITS = [(0.40, 0.50), (0.25, 0.30), (0.40, 0.30), (0.25, 0.50)]
RULES = ['N16', 'N20', 'W10', 'W20', 'W10L', 'W10hl', 'W20hl']
FEE = 0.001


@njit
def dense(sec, p, A, B):
    n = B - A; O = np.full(n, np.nan); H = np.full(n, np.nan); Lo = np.full(n, np.nan); C = np.full(n, np.nan)
    for k in range(len(sec)):
        j = sec[k] - A
        if 0 <= j < n:
            O[j] = p[k, 0]; H[j] = p[k, 1]; Lo[j] = p[k, 2]; C[j] = p[k, 3]
    last = np.nan
    for j in range(n):
        if C[j] == C[j]:
            last = C[j]
        elif last == last:
            O[j] = last; H[j] = last; Lo[j] = last; C[j] = last
    first = np.nan
    for j in range(n):
        if C[j] == C[j]:
            first = O[j]; break
    for j in range(n):
        if C[j] == C[j]:
            break
        O[j] = first; H[j] = first; Lo[j] = first; C[j] = first
    return O, H, Lo, C


@njit
def whip(C, a, b, win):
    """Для кожної секунди s з [a, b): найбільше падіння і найбільший ріст (за закриттями) у вікні [s-win+1, s]."""
    n = b - a; dd = np.zeros(n); ru = np.zeros(n)
    for s in range(a, b):
        mx = C[s - win + 1]; mn = C[s - win + 1]; d = 0.0; r = 0.0
        for q in range(s - win + 2, s + 1):
            x = C[q]
            if x > mx:
                mx = x
            if x < mn:
                mn = x
            if (mx - x) / mx > d:
                d = (mx - x) / mx
            if (x - mn) / mn > r:
                r = (x - mn) / mn
        dd[s - a] = d; ru[s - a] = r
    return dd, ru


@njit
def whip_hl(H, Lo, a, b, win):
    """Описово: падіння/ріст між різними секундами за максимумами й мінімумами секундних свічок (порядок відомий)."""
    n = b - a; dd = np.zeros(n); ru = np.zeros(n)
    for s in range(a, b):
        mx = H[s - win + 1]; mn = Lo[s - win + 1]; d = 0.0; r = 0.0
        for q in range(s - win + 2, s + 1):
            if (mx - Lo[q]) / mx > d:
                d = (mx - Lo[q]) / mx
            if (H[q] - mn) / mn > r:
                r = (H[q] - mn) / mn
            if H[q] > mx:
                mx = H[q]
            if Lo[q] < mn:
                mn = Lo[q]
        dd[s - a] = d; ru[s - a] = r
    return dd, ru


@njit
def sim(H, Lo, C, s, E, stop, tp, tend, pess):
    """Шорт з входом E після сигналу в секунду s. Повертає (ціна виходу, вид 1=тейк -1=стоп 0=час, секунда виходу)."""
    st = E * (1 + stop); tk = E * (1 - tp)
    for k in range(s + 2, tend):
        if H[k] >= st:
            if pess:
                w = st * 1.003
                for q in range(k, min(k + 4, len(H))):
                    w = max(w, H[q])
                return w, -1, k
            return max(st * 1.003, C[k]), -1, k
        if Lo[k] <= tk:
            return tk, 1, k
    return C[tend - 1], 0, tend - 1


HCACHE = {}
LV = (2, 3, 5, 10, 25, 50)


def hourly(sym):
    if sym not in HCACHE:
        parts = []
        for d, yi in DIRS:
            fn = os.path.join(d, sym + '.npz')
            if os.path.exists(fn):
                try:
                    parts.append(L.load(fn))
                except Exception:  # noqa: BLE001
                    pass
        df = pd.concat(parts).sort_index() if parts else pd.DataFrame()
        if len(df):
            df = df[~df.index.duplicated(keep='last')]; df = df.reindex(pd.RangeIndex(int(df.index.min()), int(df.index.max()) + 1)); df['fr'] = df.fr.fillna(0.0)
        HCACHE[sym] = df
    return HCACHE[sym]


def fr_series(sym, i):
    df = hourly(sym)
    return df.fr if len(df) else pd.Series(dtype=float)


def smap(sym, i, p0):
    """Карта перед сквізом (години i-1440…i-1): живі рівні ліквідацій шортів (ціна, $) і профіль обсягу."""
    df = hourly(sym); g = df.loc[max(int(df.index.min()), i - 1440):i - 1]
    c = g.c.values; h = g.h.values; oi = g.oi.values; qv = g.qv.values; n = len(c)
    d = np.r_[0, np.diff(oi)]; d = np.where(np.isfinite(d) & (d > 0), d, 0) * np.nan_to_num(c)
    hs = np.nan_to_num(h, nan=-np.inf); suf = np.r_[np.maximum.accumulate(hs[::-1])[::-1][1:], -np.inf]  # максимум після години відкриття
    lv = np.array(LV, float); S = (c[:, None] * (1 + 0.9 / lv[None, :])); alive = S > suf[:, None]
    lvl = S[alive]; amt = np.repeat(d[:, None] / len(LV), len(LV), axis=1)[alive]
    den = oi[-1] * c[-1] if np.isfinite(oi[-1] * c[-1]) and oi[-1] * c[-1] > 0 else np.nan
    vq = np.nan_to_num(qv); vt = vq.sum()
    return dict(lvl=lvl, amt=amt, den=den, c=c, vq=vq, vt=vt, d=d)


def fuel(M, a, b):
    m = (M['lvl'] > a) & (M['lvl'] <= b)
    return M['amt'][m].sum() / M['den']


def buyers(M, a, b):
    m = (M['c'] >= a) & (M['c'] < b)
    return M['vq'][m].sum() / M['vt'] if M['vt'] > 0 else np.nan


def main():
    E = pd.read_csv(os.path.join(HERE, 'replay', 'sqz_events.csv'))
    rows = []; feats = []; evs = []
    for ev in E.itertuples():
        fn = os.path.join(TD, '%s_%d.npz' % (ev.sym, ev.t))
        if not os.path.exists(fn):
            print('нема секунд:', ev.sym, ev.t); continue
        z = np.load(fn); i = int(ev.t); A, B = (i - 1) * 3600, (i + 31) * 3600
        O, H, Lo, C = dense(z['sec'], z['p'], A, B)
        bq = np.zeros(B - A); sq = np.zeros(B - A); nn = np.zeros(B - A)
        jj = z['sec'] - A; g = (jj >= 0) & (jj < B - A); bq[jj[g]] = z['v'][g, 0]; sq[jj[g]] = z['v'][g, 1]; nn[jj[g]] = z['n'][g]
        p0 = float(ev.p0); w0 = 3600; w1 = 8 * 3600  # вікно сигналів: від години i до кінця години i+6 (індекси від A)
        up = np.flatnonzero(H[w0:3 * 3600] >= 1.3 * p0)
        if not len(up):
            print('нема старту сквізу:', ev.sym, i); continue
        s0 = w0 + up[0]
        dd, ru = whip(C, s0, w1, 60)
        top = s0 + int(np.argmax(C[s0:w1])); mx = C[top] / p0
        back = np.flatnonzero(C[top:top + 86400] <= 1.3 * p0)
        evs.append(dict(sym=ev.sym, t=i, mx=mx, top_min=(top - s0) / 60, back_h=back[0] / 3600 if len(back) else np.nan,
                        hi24=np.max(H[s0:min(B - A, s0 + 86400)]) / p0))
        fr = fr_series(ev.sym, i)
        M = smap(ev.sym, i, p0); hdf = hourly(ev.sym)
        hh6 = hdf.h.loc[i:i + 6].max() / p0; hh24 = hdf.h.loc[i:i + 24].max() / p0
        evs[-1].update(fuel_16_3=fuel(M, 1.6 * p0, 3 * p0), fuel_1_16=fuel(M, p0, 1.6 * p0), buy_16_3=buyers(M, 1.6 * p0, 3 * p0), buy_3_up=buyers(M, 3 * p0, 1e18),
                       oi_16_3=M['d'][(M['c'] >= 1.6 * p0) & (M['c'] < 3 * p0)].sum() / M['den'], h6=hh6, cont3=hh24 >= 3)
        sig = {}
        for nm, lev in (('N16', 1.6), ('N20', 2.0)):
            q = np.flatnonzero(H[s0:w1] >= lev * p0)
            if len(q):
                sig[nm] = s0 + q[0]
        okc = C[s0:w1] >= 1.6 * p0
        for nm, x in (('W10', 0.10), ('W20', 0.20)):
            q = np.flatnonzero(okc & (dd >= x) & (ru >= x))
            if len(q):
                sig[nm] = s0 + q[0]
        dh, rh = whip_hl(H, Lo, s0, w1, 60)
        for nm, x in (('W10hl', 0.10), ('W20hl', 0.20)):
            q = np.flatnonzero(okc & (dh >= x) & (rh >= x))
            if len(q):
                sig[nm] = s0 + q[0]
        rmax = np.maximum.accumulate(C[s0:w1]); nohi = np.zeros(w1 - s0, bool); nohi[30:] = rmax[30:] == rmax[:-30]
        q = np.flatnonzero(okc & (dd >= 0.10) & (ru >= 0.10) & nohi)
        if len(q):
            sig['W10L'] = s0 + q[0]
        for nm, s in sig.items():
            if s + 4 >= B - A:
                continue
            tend = min(B - A, s + 1 + 86400)
            b60 = bq[max(0, s - 59):s + 1].sum(); s60 = sq[max(0, s - 59):s + 1].sum()
            ft = dict(rule=nm, sym=ev.sym, t=i, lvl=C[s] / p0, min_from_start=(s - s0) / 60, dd60=dd[s - s0], ru60=ru[s - s0], buy60=b60 / (b60 + s60 + 1e-9),
                      n60=nn[max(0, s - 59):s + 1].sum(), n_prev=nn[max(0, s - 3659):s - 59].sum() / 60, below_max=1 - C[s] / rmax[s - s0])
            mh = np.max(H[s0:s + 1]); ft['fuel_up'] = fuel(M, mh, 2 * mh)
            for pess in (0, 1):
                Ep = C[s + 1] if not pess else np.min(Lo[s + 1:s + 4])
                for stop, tp in EXITS:
                    X, kind, k = sim(H, Lo, C, s, Ep, stop, tp, tend, pess)
                    t_in, t_out = (A + s + 1) / 3600, (A + k) / 3600
                    fs = float(fr[(fr.index > t_in) & (fr.index <= t_out)].sum()) if len(fr) else 0.0
                    pn = max((Ep - X) / Ep - FEE + fs, -0.5)
                    rows.append(dict(ft, pess=pess, stop=stop, tp=tp, pn=pn, kind=kind, hold_h=(k - s - 1) / 3600))
            feats.append(ft)
    R = pd.DataFrame(rows); EVS = pd.DataFrame(evs); F = pd.DataFrame(feats)
    mid = np.median(EVS.t.values); R['half'] = np.where(R.t < mid, 1, 2)
    pickle.dump(dict(R=R, EVS=EVS, F=F), open('/tmp/sqz_res.pkl', 'wb'))
    print('Подій із секундами: %d. Вершина сквізу (за 6 год): медіана x%.2f від ціни до сквізу (25–75%%: x%.2f–x%.2f); вершина через %.0f хв (медіана) від старту.'
          % (len(EVS), EVS.mx.median(), EVS.mx.quantile(.25), EVS.mx.quantile(.75), EVS.top_min.median()))
    print('Повернення нижче x1.3 протягом доби після вершини: %d з %d (медіана через %.1f год); вище x3 за добу: %d.'
          % (EVS.back_h.notna().sum(), len(EVS), EVS.back_h.median(), (EVS.hi24 >= 3).sum()))
    print('\nПравила (стоп / тейк; на угоду; половини за часом; частка тейків):')
    for pess in (0, 1):
        print(' заповнення: %s' % ('базове (наступна секунда)' if not pess else 'песимістичне (найгірше за 3 с)'))
        for stop, tp in EXITS:
            print('  стоп %d / тейк %d:' % (stop * 100, tp * 100))
            for nm in RULES:
                Z = R[(R.rule == nm) & (R.pess == pess) & (R.stop == stop) & (R.tp == tp)]
                if not len(Z):
                    print('    %-5s сигналів нема' % nm); continue
                h1, h2 = Z[Z.half == 1].pn.mean() * 100, Z[Z.half == 2].pn.mean() * 100
                print('    %-5s угод %2d: %+6.1f%% (медіана %+6.1f%%) | половини %+6.1f%% (%d) / %+6.1f%% (%d) | тейків %3.0f%%, стопів %3.0f%%'
                      % (nm, len(Z), Z.pn.mean() * 100, Z.pn.median() * 100, h1, (Z.half == 1).sum(), h2, (Z.half == 2).sum(), (Z.kind == 1).mean() * 100, (Z.kind == -1).mean() * 100))
    P = R[(R.pess == 0) & (R.stop == 0.40) & (R.tp == 0.50)]; Pp = R[(R.pess == 1) & (R.stop == 0.40) & (R.tp == 0.50)]
    W = P[P.rule == 'W10']; N = P[P.rule == 'N16']
    ok = (len(W) >= 30 and all(W[W.half == h].pn.mean() > 0 for h in (1, 2)) and all(W[W.half == h].pn.mean() > N[N.half == h].pn.mean() for h in (1, 2))
          and Pp[Pp.rule == 'W10'].pn.mean() > 0)
    print('\nГОЛОВНЕ (W10, стоп 40 / тейк 50): угод %d, %+.1f%% (N16 %+.1f%%), половини %+.1f / %+.1f (N16 %+.1f / %+.1f), песимістично %+.1f%% → %s'
          % (len(W), W.pn.mean() * 100, N.pn.mean() * 100, W[W.half == 1].pn.mean() * 100, W[W.half == 2].pn.mean() * 100,
             N[N.half == 1].pn.mean() * 100, N[N.half == 2].pn.mean() * 100, Pp[Pp.rule == 'W10'].pn.mean() * 100, 'ЗАРАХОВАНО' if ok else 'не зараховано'))
    kw = W.sym + '_' + W.t.astype(str); kn = N.sym + '_' + N.t.astype(str)
    d = (pd.Series(W.pn.values, index=kw.values) - pd.Series(N.pn.values, index=kn.values).reindex(kw.values)).dropna()
    print('Попарно (ті самі події, %d): W10 краще за N16 у %d, гірше у %d; середня різниця %+.1f в.п.' % (len(d), (d > 0).sum(), (d < 0).sum(), d.mean() * 100))
    print('\nSQZ-M: карта перед сквізом (Спірмен з висотою сквізу за 6 год; усього / половини):')
    EVS['half'] = np.where(EVS.t < mid, 1, 2)
    for col, lab in (('fuel_16_3', 'P1 паливо 1.6–3x'), ('buy_16_3', 'P2 покупці 1.6–3x'), ('fuel_1_16', 'паливо 1–1.6x'), ('buy_3_up', 'покупці >3x'), ('oi_16_3', 'OI набраний 1.6–3x')):
        r = [EVS[[col, 'h6']].dropna().corr('spearman').iloc[0, 1]] + [EVS[EVS.half == hf][[col, 'h6']].dropna().corr('spearman').iloc[0, 1] for hf in (1, 2)]
        md = EVS[col].median(); hi_, lo_ = EVS[EVS[col] > md], EVS[EVS[col] <= md]
        print('  %-20s ρ %+.2f (%+.2f / %+.2f) | більше за медіану: висота x%.2f, пішло >x3 %d з %d | менше: x%.2f, >x3 %d з %d'
              % (lab, *r, hi_.h6.median(), hi_.cont3.sum(), len(hi_), lo_.h6.median(), lo_.cont3.sum(), len(lo_)))
    print('  медіани: паливо 1.6–3x %.3f, покупці 1.6–3x %.3f, висота x%.2f' % (EVS.fuel_16_3.median(), EVS.buy_16_3.median(), EVS.h6.median()))
    mf = W.fuel_up.median()
    for lab, Z in (('мало палива вгорі', W[W.fuel_up <= mf]), ('багато палива вгорі', W[W.fuel_up > mf])):
        print('  P3 W10 %-20s угод %d: %+.1f%% | половини %+.1f%% (%d) / %+.1f%% (%d) | тейків %.0f%%'
              % (lab, len(Z), Z.pn.mean() * 100, Z[Z.half == 1].pn.mean() * 100, (Z.half == 1).sum(), Z[Z.half == 2].pn.mean() * 100, (Z.half == 2).sum(), (Z.kind == 1).mean() * 100))
    print('\nСигнали W10: вершина (тейк 50) проти продовження (стоп 40) — ознаки в момент сигналу (медіани):')
    W2 = W.copy(); W2['res'] = np.where(W2.kind == 1, 'вершина', np.where(W2.kind == -1, 'пішло вище', 'по часу'))
    print(W2.groupby('res')[['lvl', 'min_from_start', 'dd60', 'ru60', 'buy60', 'n60', 'n_prev', 'below_max', 'fuel_up']].median().round(3).to_string())
    print(W2.groupby('res').size().to_string())
    print('\nУсі угоди W10 (стоп 40 / тейк 50, базове):')
    print(W2[['sym', 't', 'lvl', 'min_from_start', 'dd60', 'ru60', 'buy60', 'pn', 'res', 'hold_h']].assign(date=pd.to_datetime(W2.t * 3600, unit='s')).round(3).to_string())


if __name__ == '__main__':
    main()
