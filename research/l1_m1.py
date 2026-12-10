"""L1M (HYPOTHESES.md 10.12.2026): лонг L1 на хвилинних свічках. Дані — гілка bt-l1paths (sig_paths.py з SP_SIGNALS=research/replay/l1_events.csv)."""
import io, os, subprocess, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
import bth_lib as L
from search_run import DIRS

COST, SLIP, ESLIP = 0.0025, 0.003, 0.001
STOP, TP, HOLD = 0.30, 1.00, 30 * 1440


def load():
    names = sorted(x for x in subprocess.check_output(['git', 'ls-tree', '--name-only', 'origin/bt-l1paths']).decode().split() if x.startswith('paths_'))
    out = []
    for f in names:
        Z = np.load(io.BytesIO(subprocess.check_output(['git', 'show', 'origin/bt-l1paths:' + f])))
        for k in range(len(Z['idx'])):
            out.append((str(Z['sym'][k]), int(Z['t'][k]), float(Z['px'][k]), Z['P'][k].astype(np.float32)))
    return out


def fund(s, t, h0, h1):
    for d, yi in reversed(DIRS):
        fn = '%s/%s.npz' % (d, s)
        if os.path.exists(fn):
            df = L.load(fn)
            if df.index.min() <= h0 and df.index.max() >= h0:
                fr = df.fr; return float(fr[(fr.index > h0) & (fr.index <= h1)].sum())
    return 0.0


def minute(P):
    """P: хвилини від (година сигналу + 1), відносно ціни сигналу: high, low, close. Повертає (результат ціною, хв входу, хв виходу, вид) або None."""
    h, l, c = P[:, 0], P[:, 1], P[:, 2]
    k0 = 5
    if not np.isfinite(c[k0]):
        ok = np.flatnonzero(np.isfinite(c[:60]))
        if not len(ok):
            return None
        k0 = int(ok[0])
    e = c[k0] * (1 + ESLIP); S, T = e * (1 - STOP), e * (1 + TP); end = min(len(c) - 1, k0 + HOLD); prev = c[k0]
    for j in range(k0 + 1, end + 1):
        if not np.isfinite(l[j]):
            continue
        if l[j] <= S:
            fill = min(S, prev) * (1 - SLIP)                          # геп: перша доступна ціна — попереднє закриття
            return fill / e - 1, k0, j, 'стоп'
        if h[j] >= T:
            return TP, k0, j, 'тейк'
        prev = c[j]
    ok = np.flatnonzero(np.isfinite(c[:end + 1]))
    return c[ok[-1]] / e - 1, k0, int(ok[-1]), 'час' if end - k0 >= HOLD - 60 else 'кінець даних'


def hourly(P):
    """Та сама модель на годинних агрегатах з тих самих хвилин (стоп і тейк в одній годині — стоп)."""
    n = len(P) // 60 * 60; H = P[:n].reshape(-1, 60, 3); hh = np.nanmax(H[:, :, 0], 1); ll = np.nanmin(H[:, :, 1], 1); cc = H[:, -1, 2]
    e = P[5, 2] * (1 + ESLIP) if np.isfinite(P[5, 2]) else np.nan
    if not np.isfinite(e):
        return None
    S, T = e * (1 - STOP), e * (1 + TP)
    for j in range(1, min(len(hh), HOLD // 60 + 1)):
        if ll[j] <= S:
            return -STOP - SLIP, j
        if hh[j] >= T:
            return TP, j
    ok = np.flatnonzero(np.isfinite(cc[:HOLD // 60 + 1])); return cc[ok[-1]] / e - 1, int(ok[-1])


def main():
    ev = pd.read_csv('research/replay/l1_events.csv'); src = {(r.sym, int(r.t)): r.src for r in ev.itertuples()}
    rows = []
    for s, t, px, P in load():
        m = minute(P); hr = hourly(P)
        if m is None or hr is None:
            continue
        pn, k0, ke, kind = m; f = fund(s, t, t + 1 + k0 // 60, t + 1 + ke // 60)
        rows.append(dict(s=s, t=t, src=src.get((s, t)), kind=kind, days=(ke - k0) / 1440, r=pn - COST + (-f), rh=hr[0] - COST + (-f)))
    R = pd.DataFrame(rows); R = R[R.kind != 'кінець даних'] if (R.kind != 'кінець даних').sum() > 0.8 * len(R) else R
    print('угод: %d (неповних даних відкинуто: %d); виходи: %s' % (len(R), len(rows) - len(R), R.kind.value_counts().to_dict()))
    for lab, m in (('усі', R.r > -9), ('П1 (кап. наближена)', R.src.str.startswith('П1')), ('останній рік (кап. історична)', R.src.str.startswith('ост'))):
        x = R[m]; v = x.r.sort_values()
        print('  %-30s %3d угод: хвилинна модель %+.2f%% на угоду (годинна з тих самих даних %+.2f%%), без 5 найкращих %+.2f%%, плюсових %.0f%%, середнє утримання %.1f дн.'
              % (lab, len(x), x.r.mean() * 100, x.rh.mean() * 100, v.iloc[:-5].mean() * 100, (x.r > 0).mean() * 100, x.days.mean()))
    st = R[R.kind == 'стоп']; print('  стопи: %d, середній вихід %+.1f%% (модель −30.3%%), найгірший %+.1f%%' % (len(st), (st.r + COST).mean() * 100, (st.r + COST).min() * 100))
    a, b, c = R.r.mean() * 100, R[R.src.str.startswith('П1')].r.mean(), R[R.src.str.startswith('ост')].r.mean()
    print('→ %s' % ('ЗАРАХОВАНО' if a >= 5 and R.r.sort_values().iloc[:-5].mean() > 0 and b > 0 and c > 0 else 'НЕ ЗАРАХОВАНО'))
    R.to_pickle('/tmp/l1_m1.pkl')


if __name__ == '__main__':
    main()
