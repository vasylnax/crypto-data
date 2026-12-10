"""Зшиті дані (bth_y3 + bth_y2 + bth_local в один ряд по монеті), ознаки і рушій виходів для RR / WS2 (HYPOTHESES.md 11.12.2026)."""
import glob, gzip, json, os, subprocess, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
from numba import njit
import bth_lib as L

DIRS = ['/tmp/bth_y3', '/tmp/bth_y2', '/tmp/bth_local']
T_Y2, T_L = 1730419200 // 3600, 1761955200 // 3600              # 01.11.2024, 01.11.2025 (UTC), години
SKIP = {'BTCUSDT', 'ETHUSDT', 'USDCUSDT', 'BTCDOMUSDT', 'FDUSDUSDT', 'TUSDUSDT', 'USDPUSDT', 'EURUSDT'}
COST, SLIP = 0.0025, 0.003
# не-крипто контракти Binance (акції, фонди, метали, сировина, валюти): список tt_run + знайдені 11.12.2026 у даних
_T1 = 'PAXG XAUT XAU XAG XPT XPD COPPER NATGAS AAPL AMD AMZN ARM AVGO BABA COIN CRCL GME GOOGL HOOD IBM INTC META MSFT MSTR MU NFLX NVDA ORCL PLTR QCOM QQQ SMCI SNDK SPY TSLA TSM UBER XOM'
_T2 = ('AAOI ADBE ALAB AMAT APP ASML ASTS AXTI BAC BMNR CBRS CIEN COHR CRDO CRWD CSCO CVNA DIS DKNG EWY FLNC FWDI GEV GLW GPRO HPE IONQ IREN JPM KLAC LITE LRCX MARA MDB MRVL MSTU NKE NVO OKLO '
       'PANW PENG PFE PYPL RIVN RKLB RUM SHOP SMH SNOW SOFI SOXL SOXS SQQQ TEM TER TQQQ TSLL USAR VRT VST WDC WMT ZM '
       'ABBV ACN AKAM ALL AMC AMGN ANET ANTHROPIC APLD BITO BLUEBIRD BRKB BWET BX BYD BZ CAT CEG CL CRML CRM CSOPSAMSUNG2L CSOPSKHYNIX2L CXMT DDOG EBAY EIDO EQT EWJ EWT EWZS EWZ FRHC GDX '
       'GIGADEV GS GTLB HANMI HD HK0625 HK0700 HK0992 HK1810 HUT HYUNDAI IBKR INTW IR IWM KODEX200 KORU KO KSTR KUAISHOU LGELECTRONICS MCD MEITUAN MELI MINIMAX MP MRK MRNA MUU MVLL NAVER NET NOK NOW '
       'NVDL OPENAI OURA PATH PAYP PDD POPMART RDW SAMSUNGEM SAMSUNG SHAZ SKHYNIX SKUU SMR SNPS SNXX SONY STM STXX TBT TENCENT TMF TWST TXN TZA UNH UNITREE URNM USDBRL UVXY V VKTX XBI XLE '
       'ZCSH ZHIPU ZHONGJI ZS DEFI FOOTBALL ONDS SKDD INTW')
TRADFI = {s + 'USDT' for s in (_T1 + ' ' + _T2).split()}


def all_names():
    n = set()
    for d in DIRS:
        n |= {os.path.basename(f)[:-4] for f in glob.glob(d + '/*.npz')}
    return sorted(n - SKIP - TRADFI)


def load_st(s):
    parts = []
    for d in DIRS:
        fn = '%s/%s.npz' % (d, s)
        if os.path.exists(fn):
            try:
                parts.append(L.load(fn))
            except Exception:  # noqa: BLE001
                pass
    if not parts:
        return None
    df = pd.concat(parts); df = df[~df.index.duplicated(keep='last')].sort_index()
    ix = pd.RangeIndex(int(df.index.min()), int(df.index.max()) + 1); df = df.reindex(ix)
    df['fr'] = df.fr.fillna(0.0); df['flast'] = df.flast.ffill()
    return df


CG3 = os.environ.get('ST_SUP') == 'cg3'      # капіталізація за 3 роки зі зниклими монетами (CoinGecko Analyst, гілка bt-cg3); без заповнення назад


def supply_hist():
    """Монет в обігу (в одиницях контракту) по днях: історія CoinGecko з 11.12.2025 (гілки bt-cg, bt-cg2) або, з ST_SUP=cg3, з 01.10.2023 (bt-cg3)."""
    S = {}
    for br, fn in ((('bt-cg3', 'cg3_hist.json.gz'),) if CG3 else (('bt-cg', 'cg_hist.json.gz'), ('bt-cg2', 'cg_hist.json.gz'))):
        try:
            J = json.loads(gzip.decompress(subprocess.check_output(['git', 'show', 'origin/%s:%s' % (br, fn)], stderr=subprocess.DEVNULL,
                                                                   cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))
        except Exception:  # noqa: BLE001
            continue
        for s, v in J.items():
            if s in TRADFI or s in SKIP:
                continue
            px = {int(p[0] // 86400000): p[1] for p in v['px'] or [] if p[1]}; mc = {int(p[0] // 86400000): p[1] for p in v['mc'] or [] if p[1]}
            d = {k: mc[k] / px[k] / v['mult'] for k in mc if k in px and mc[k] > 0}
            if len(d) > 30:
                S[s] = pd.Series(d).sort_index()
    return S


def liq(df, W=168, LEV=(10, 25, 50)):
    """Оцінена з приросту OI карта ліквідацій: частка OI з рівнями шорт-ліквідацій до +10% зверху і лонг-ліквідацій до −10% знизу (як research/liq_run.py)."""
    c = df.c.values; h = df.h.values; l = df.l.values; oi = df.oi.values; n = len(c)
    d = np.r_[0, np.diff(oi)]; d = np.where(np.isfinite(d) & (d > 0), d, 0) * c / len(LEV)
    up = np.zeros(n); dn = np.zeros(n); MH = np.full(n, -np.inf); ML = np.full(n, np.inf)
    with np.errstate(all='ignore'):
        for k in range(1, W + 1):
            hs = np.r_[np.full(k - 1, np.nan), h[:n - k + 1]] if k > 1 else h
            ls = np.r_[np.full(k - 1, np.nan), l[:n - k + 1]] if k > 1 else l
            MH = np.fmax(MH, hs); ML = np.fmin(ML, ls)
            pc = np.r_[np.full(k, np.nan), c[:n - k]]; dd = np.r_[np.zeros(k), d[:n - k]]
            for lv in LEV:
                s = pc * (1 + 0.9 / lv); g = pc * (1 - 0.9 / lv)
                up += np.where((s > MH) & (s <= c * 1.10), dd, 0); dn += np.where((g < ML) & (g >= c * 0.90), dd, 0)
        den = oi * c
        return up / den, dn / den


OLD = ['r1', 'r4', 'r24', 'r72', 'r168', 'oi4', 'oi24', 'oi72', 'f', 'fmin72', 'crowd', 'dcrowd24', 'toppos', 'dtop24', 'fnet24', 'snet24', 'vrel',
       'from_lo90', 'dist_hi168', 'rng24', 'loi', 'lqv', 'basis', 'age', 'btc24', 'mkt24']
NEW = ['om', 'lcap', 'oiturn', 'r720', 'r2160', 'oi168', 'oi720', 'fsum168', 'vol168', 'dhi30', 'dhi90', 'dhi180', 'lo30', 'maxpump90', 'npump90', 'lr', 'up10', 'dn10', 'btc168', 'mkt168']
FEAT = OLD + NEW
FN = {'r1': 'ціна за 1 год', 'r4': 'ціна за 4 год', 'r24': 'ціна за 24 год', 'r72': 'ціна за 72 год', 'r168': 'ціна за 7 діб', 'oi4': 'OI за 4 год', 'oi24': 'OI за 24 год',
      'oi72': 'OI за 72 год', 'f': 'фандинг, %', 'fmin72': 'мін. фандинг за 72 год, %', 'crowd': 'натовп: лонг/шорт рахунків', 'dcrowd24': 'натовп: зміна за 24 год',
      'toppos': 'топи: лонг/шорт позицій', 'dtop24': 'топи: зміна за 24 год', 'fnet24': 'потік тейкерів ф\'ючерс', 'snet24': 'потік тейкерів спот', 'vrel': 'обсяг / тижневий',
      'from_lo90': 'від мінімуму 90 днів', 'dist_hi168': 'від максимуму 7 днів', 'rng24': 'розмах за 24 год', 'loi': 'log10 OI $', 'lqv': 'log10 обіг 24 год $',
      'basis': 'базис ф\'ючерс/спот', 'age': 'вік лістингу, год', 'btc24': 'біткоїн за 24 год', 'mkt24': 'ринок (медіана) за 24 год',
      'om': 'OI / капіталізація', 'lcap': 'log10 капіталізації $', 'oiturn': 'OI / добовий обіг', 'r720': 'ціна за 30 діб', 'r2160': 'ціна за 90 діб', 'oi168': 'OI за 7 діб',
      'oi720': 'OI за 30 діб', 'fsum168': 'сума фандингу за 7 діб, %', 'vol168': 'волатильність за 7 діб', 'dhi30': 'від максимуму 30 діб', 'dhi90': 'від максимуму 90 діб',
      'dhi180': 'від максимуму 180 діб', 'lo30': 'від мінімуму 30 діб', 'maxpump90': 'найбільший ріст за 72 год у попередні 90 днів', 'npump90': 'ростів >= +50% за 90 днів',
      'lr': 'карта ліквідацій: верх / низ', 'up10': 'карта: шорт-ліквідації до +10%', 'dn10': 'карта: лонг-ліквідації до −10%', 'btc168': 'біткоїн за 7 діб', 'mkt168': 'ринок (медіана) за 7 діб'}


def market_ctx(names):
    """Біткоїн і медіана ринку за 24 год / 7 діб на спільній осі часу."""
    B = load_st('BTCUSDT'); t0, t1 = int(B.index.min()), int(B.index.max()); n = t1 - t0 + 1
    R24 = np.full((len(names), n), np.nan, np.float32); R168 = np.full((len(names), n), np.nan, np.float32)
    for k, s in enumerate(names):
        df = load_st(s)
        if df is None:
            continue
        c = df.c.reindex(pd.RangeIndex(t0, t1 + 1))
        R24[k] = (c / c.shift(24) - 1).values; R168[k] = (c / c.shift(168) - 1).values
    with np.errstate(all='ignore'):
        ix = pd.RangeIndex(t0, t1 + 1)
        ctx = pd.DataFrame({'btc24': (B.c / B.c.shift(24) - 1).values, 'btc168': (B.c / B.c.shift(168) - 1).values,
                            'mkt24': np.nanmedian(R24, axis=0), 'mkt168': np.nanmedian(R168, axis=0)}, index=ix)
    return ctx


def feats(df, ctx, sup=None):
    """Усі ознаки на закриття години. sup — Series монет в обігу по днях (або None)."""
    F = L.feats(df); c, h, l, oi = df.c, df.h, df.l, df.oi; ix = df.index; t = ix.values
    with np.errstate(all='ignore'):
        F['oi72'] = oi / oi.shift(72) - 1
        F['dist_hi168'] = c / h.rolling(168, min_periods=48).max() - 1
        F['rng24'] = h.rolling(24, min_periods=18).max() / l.rolling(24, min_periods=18).min() - 1
        F['loi'] = np.log10((oi * c).clip(lower=1)); F['lqv'] = np.log10(F.qv24.clip(lower=1)); F['basis'] = c / df.sc - 1
        qv = df.qv.fillna(0).values; first = int(np.argmax(qv > 0)) if (qv > 0).any() else 0
        F['age'] = (np.arange(len(df), dtype=float) - first) if (first > 48 or t[0] > ctx.index[0] + 48) else np.nan
        for k in ('btc24', 'mkt24', 'btc168', 'mkt168'):
            F[k] = ctx[k].reindex(ix).values
        day = t // 24; caph = np.zeros(len(t), bool)
        if sup is not None and len(sup):
            su = sup.reindex(np.arange(day.min(), day.max() + 1)).ffill(limit=3)
            caph = su.reindex(day).notna().values                                   # історична капіталізація є на цю добу
            su = (su if CG3 else su.bfill()).reindex(day).values                    # раніше за історію — найраніша відома кількість монет (наближено); з CG3 — без значення
            om = oi.values / su; om[~(om <= 5)] = np.nan                            # OI > 5 капіталізацій — зламані дані
            F['om'] = om; F['lcap'] = np.log10(np.clip(su * c.values, 1, None))
        else:
            F['om'] = np.nan; F['lcap'] = np.nan
        F['caph'] = caph
        F['oiturn'] = (oi * c) / F.qv24
        F['r720'] = c / c.shift(720) - 1; F['r2160'] = c / c.shift(2160) - 1
        F['oi168'] = oi / oi.shift(168) - 1; F['oi720'] = oi / oi.shift(720) - 1
        F['fsum168'] = df.fr.rolling(168, min_periods=100).sum() * 100
        F['vol168'] = np.log(c / c.shift(1)).rolling(168, min_periods=100).std()
        F['dhi30'] = c / h.rolling(720, min_periods=600).max() - 1
        F['dhi90'] = c / h.rolling(2160, min_periods=1500).max() - 1
        F['dhi180'] = c / h.rolling(4320, min_periods=3000).max() - 1
        F['lo30'] = c / l.rolling(720, min_periods=600).min() - 1
        F['lo90b'] = c / l.rolling(2160, min_periods=1500).min() - 1               # як у L1 (бот вимагає >= 1500 годин історії)
        r72 = c / c.shift(72) - 1; up = ((r72 >= 0.5) & (r72.shift(1) < 0.5)).astype(float)
        F['maxpump90'] = r72.shift(168).rolling(1992, min_periods=1300).max()
        F['npump90'] = up.shift(168).rolling(1992, min_periods=1300).sum()
        lu, ld = liq(df); F['up10'] = lu; F['dn10'] = ld; F['lr'] = lu / (ld + 1e-9)
    return F


# ---------- рушій виходів ----------
L_ST = np.array([0.10, 0.20, 0.30, 0.50]); L_TP = np.array([0.20, 0.50, 1.00, 2.00, 1e9]); S_ST = np.array([0.10, 0.20, 0.30, 0.50]); S_TP = np.array([0.15, 0.30, 0.50, 1e9])
HOLDS = np.array([72, 168, 336, 720]); TRAILS = np.array([0.15, 0.25, 0.40]); THOLDS = np.array([168, 336, 720])


def exit_names(side):
    ST, TP = (L_ST, L_TP) if side > 0 else (S_ST, S_TP); out = []
    for a in ST:
        for b in TP:
            for hd in HOLDS:
                out.append('стоп %d / %s / %d діб' % (a * 100, 'тейк %d%%' % (b * 100) if b < 1e6 else 'без тейка', hd // 24))
    for a in TRAILS:
        for hd in THOLDS:
            out.append('трейлінг %d%% / %d діб' % (a * 100, hd // 24))
    return out


def exit_days(side):
    ST, TP = (L_ST, L_TP) if side > 0 else (S_ST, S_TP)
    return np.array([hd / 24 for a in ST for b in TP for hd in HOLDS] + [hd / 24 for a in TRAILS for hd in THOLDS])


@njit(cache=True)
def cube(h, l, c, P, rows, side, ST, TP, HOLDS, TRAILS, THOLDS, COST, SLIP, tail):
    """Результати всіх виходів для входів rows (вхід за c[i]). side +1 лонг, −1 шорт. P — накопичена сума фандингу.
    У годині спершу стоп, потім тейк. Трейлінг: рівень від екстремуму попередніх годин; якщо година закрилась за рівнем від нового екстремуму — вихід за закриттям.
    tail=True (монету знято з торгів до кінця даних): якщо утримання довше за дані — вихід за останнім закриттям (розрахунок при делістингу), а не пропуск."""
    nS, nT, nH, nR, nRH = len(ST), len(TP), len(HOLDS), len(TRAILS), len(THOLDS)
    E = nS * nT * nH + nR * nRH; out = np.full((len(rows), E), np.nan, np.float32); N = len(c); HM = HOLDS[-1]; BIG = 10 ** 9
    js = np.empty(nS, np.int64); jt = np.empty(nT, np.int64); jr = np.empty(nR, np.int64); pr = np.empty(nR)
    for k in range(len(rows)):
        i = rows[k]; e = c[i]
        if not (e > 0):
            continue
        for a in range(nS):
            js[a] = BIG
        for a in range(nT):
            jt[a] = BIG
        for a in range(nR):
            jr[a] = BIG; pr[a] = 0.0
        ext = e; last = min(i + HM, N - 1)
        for j in range(i + 1, last + 1):
            hj = h[j]; lj = l[j]
            if not (hj > 0) or not (lj > 0):
                continue
            if side > 0:
                for a in range(nS):
                    if js[a] == BIG and lj <= e * (1 - ST[a]):
                        js[a] = j
                for a in range(nT):
                    if jt[a] == BIG and hj >= e * (1 + TP[a]):
                        jt[a] = j
                for a in range(nR):
                    if jr[a] == BIG and lj <= ext * (1 - TRAILS[a]):
                        jr[a] = j; pr[a] = ext * (1 - TRAILS[a]) / e - 1
                if hj > ext:
                    ext = hj
                cj = c[j]
                if cj > 0:
                    for a in range(nR):
                        if jr[a] == BIG and cj <= ext * (1 - TRAILS[a]):
                            jr[a] = j; pr[a] = cj / e - 1
            else:
                for a in range(nS):
                    if js[a] == BIG and hj >= e * (1 + ST[a]):
                        js[a] = j
                for a in range(nT):
                    if jt[a] == BIG and lj <= e * (1 - TP[a]):
                        jt[a] = j
                for a in range(nR):
                    if jr[a] == BIG and hj >= ext * (1 + TRAILS[a]):
                        jr[a] = j; pr[a] = 1 - ext * (1 + TRAILS[a]) / e
                if lj < ext:
                    ext = lj
                cj = c[j]
                if cj > 0:
                    for a in range(nR):
                        if jr[a] == BIG and cj >= ext * (1 + TRAILS[a]):
                            jr[a] = j; pr[a] = 1 - cj / e
        P0 = P[i + 1] if i + 1 < N else P[N - 1]
        for hi in range(nH):
            hd = HOLDS[hi]; end = i + hd
            if end + 1 >= N:
                if not tail or i + 2 >= N:
                    continue
                end = N - 1
            q = end
            while q > i and not (c[q] > 0):
                q -= 1
            ct = side * (c[q] / e - 1) if q > i else np.nan
            ft = P[min(end + 1, N - 1)] - P0
            for a in range(nS):
                sj = js[a] if js[a] <= end else BIG
                for b in range(nT):
                    tj = jt[b] if jt[b] <= end else BIG
                    if sj < BIG and sj <= tj:
                        r = -ST[a] - SLIP - COST - side * (P[sj] - P0)
                    elif tj < BIG:
                        r = TP[b] - COST - side * (P[tj] - P0)
                    else:
                        r = ct - COST - side * ft
                    out[k, (a * nT + b) * nH + hi] = r
        base = nS * nT * nH
        for hi in range(nRH):
            hd = THOLDS[hi]; end = i + hd
            if end + 1 >= N:
                if not tail or i + 2 >= N:
                    continue
                end = N - 1
            q = end
            while q > i and not (c[q] > 0):
                q -= 1
            ct = side * (c[q] / e - 1) if q > i else np.nan
            ft = P[min(end + 1, N - 1)] - P0
            for a in range(nR):
                if jr[a] <= end:
                    r = pr[a] - SLIP - COST - side * (P[jr[a]] - P0)
                else:
                    r = ct - COST - side * ft
                out[k, base + a * nRH + hi] = r
    return out


def run_cube(df, rows, side, tail=False):
    h, l, c = (df[k].values.astype(np.float64) for k in ('h', 'l', 'c')); P = np.cumsum(df.fr.values.astype(np.float64))
    ST, TP = (L_ST, L_TP) if side > 0 else (S_ST, S_TP)
    return cube(h, l, c, P, np.asarray(rows, np.int64), side, ST, TP, HOLDS, TRAILS, THOLDS, COST, SLIP, tail)


def exit_index(side, stop, tp, hold):
    ST, TP = (L_ST, L_TP) if side > 0 else (S_ST, S_TP)
    a = int(np.argmin(np.abs(ST - stop))); b = int(np.argmin(np.abs(TP - tp))); hi = int(np.argmin(np.abs(HOLDS - hold)))
    return (a * len(TP) + b) * len(HOLDS) + hi


@njit(cache=True)
def dedup_rows(ci, t, idx, gap):
    keep = np.zeros(len(idx), np.bool_); lc = -1; lt = -10 ** 9
    for k in range(len(idx)):
        i = idx[k]
        if ci[i] != lc or t[i] >= lt + gap:
            keep[k] = True; lc = ci[i]; lt = t[i]
    return idx[keep]


def tweek(v, t):
    wk = np.asarray(t) // 168; u, inv = np.unique(wk, return_inverse=True); ws = np.bincount(inv, weights=np.asarray(v, float))
    return float(ws.mean() / (ws.std(ddof=1) / np.sqrt(len(ws)))) if len(ws) > 2 and ws.std() > 0 else float('nan')
