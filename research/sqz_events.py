"""SQZ (HYPOTHESES.md 10.12.2026): події «впала на 70%+ від піку за 60 днів, потім сквіз +80% за 1–2 год» з годинних даних Binance.
Пише research/replay/sqz_events.csv (лише події та опис стану ДО сквізу, без результатів)."""
import glob, os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import numpy as np, pandas as pd
import bth_lib as L
from search_run import DIRS, T_Y2, T_L, SKIP
from tt_run import TRADFI

SQ = float(os.environ.get('SQZ_X', '1.8'))
X0 = float(os.environ.get('SQZ_X0', '1.3'))
DROP = float(os.environ.get('SQZ_DROP', '0.30'))
OUTF = os.environ.get('SQZ_OUTF', os.path.join(HERE, 'replay', 'sqz_events.csv'))
EXCL = os.environ.get('SQZ_EXCL', '')


def main():
    rows = []; ex = {}
    for xf in [x for x in EXCL.split(',') if x]:
        for r in pd.read_csv(xf).itertuples():
            ex.setdefault(r.sym, []).append(int(r.t))
    for d, yi in DIRS:
        lo, hi = {0: (0, T_Y2), 1: (T_Y2, T_L), 2: (T_L, 10 ** 9)}[yi]
        for fn in sorted(glob.glob(d + '/*.npz')):
            s = os.path.basename(fn)[:-4]
            if s in SKIP or s in TRADFI:
                continue
            try:
                df = L.load(fn)
            except Exception:  # noqa: BLE001
                continue
            ix = pd.RangeIndex(int(df.index.min()), int(df.index.max()) + 1); df = df.reindex(ix)
            t = df.index.values; h = df.h.values; c = df.c.values
            peak = df.h.rolling(1440, min_periods=720).max().shift(1).values
            p0 = df.c.shift(1).values; h1 = df.h.shift(-1).values
            m = (t >= lo) & (t < hi) & (p0 > 0) & (p0 <= DROP * peak) & (h >= X0 * p0) & (np.fmax(h, np.nan_to_num(h1, nan=0)) >= SQ * p0)
            free = -1
            for i in np.flatnonzero(m):
                if i < free:
                    continue
                if any(abs(int(t[i]) - e) <= 72 for e in ex.get(s, [])):
                    continue
                free = i + 72
                oi7 = df.oi.values[i - 1] / df.oi.values[i - 169] - 1 if i >= 169 and df.oi.values[i - 169] > 0 else np.nan
                rows.append(dict(sym=s, t=int(t[i]), p0=p0[i], drop=1 - p0[i] / peak[i], sq=max(h[i], np.nan_to_num(h1[i], nan=0)) / p0[i] - 1,
                                 fund=df.flast.values[i - 1] * 100 if np.isfinite(df.flast.values[i - 1]) else np.nan, oi7=oi7,
                                 qv24=np.nansum(df.qv.values[max(0, i - 24):i])))
    E = pd.DataFrame(rows).sort_values('t').reset_index(drop=True)
    E.to_csv(OUTF, index=False, float_format='%.6g')
    E['date'] = pd.to_datetime(E.t * 3600, unit='s')
    print('подій %d (поріг сквізу x%.1f), монет %d' % (len(E), SQ, E.sym.nunique()))
    print(E.groupby(E.date.dt.to_period('Q')).size().to_string())
    print(E[['drop', 'sq', 'fund', 'oi7', 'qv24']].describe().round(3).to_string())
    print(E.tail(15).to_string())


if __name__ == '__main__':
    main()
