"""OML / кандидат A на останньому році з ІСТОРИЧНОЮ капіталізацією (CoinGecko, гілка bt-cg) замість теперішньої кількості монет."""
import glob, gzip, json, math, os, subprocess, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
import bth_lib as L, trap_run as TP
from oml_run import EX, EXN, long_out, tweek
from search_run import T_L
_src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'liq_run.py')).read()
exec("W=168; LEV=(10,25,50)\n" + _src.split("W=168; LEV=(10,25,50)")[1].split("def first(")[0])


DEAD = set()


def supply_hist():
    J = json.loads(gzip.decompress(subprocess.check_output(['git', 'show', 'origin/bt-cg:cg_hist.json.gz']))); S = {}
    try:                                                                # окремий прогін для монет поза топ-4000 CoinGecko (мертві/малі)
        J2 = json.loads(gzip.decompress(subprocess.check_output(['git', 'show', 'origin/bt-cg2:cg_hist.json.gz'], stderr=subprocess.DEVNULL)))
        DEAD.update(J2); J.update(J2)
    except Exception:  # noqa: BLE001
        pass
    for s, v in J.items():
        px = {int(p[0] // 86400000): p[1] for p in v['px'] or [] if p[1]}; mc = {int(p[0] // 86400000): p[1] for p in v['mc'] or [] if p[1]}
        d = {k: mc[k] / px[k] / v['mult'] for k in mc if k in px and mc[k] > 0}       # монет в обігу в одиницях контракту
        if len(d) > 30:
            S[s] = pd.Series(d).sort_index()
    return S


def main():
    SH = supply_hist(); print('монет з історичною капіталізацією:', len(SH))
    J = [EX.index((0.5, 1e9, 336)), EX.index((0.3, 1.0, 336))]; rows = []
    for s, sup in SH.items():
        try:
            df = L.load('/tmp/bth_local/%s.npz' % s)
        except Exception:  # noqa: BLE001
            continue
        ix = pd.RangeIndex(int(df.index.min()), int(df.index.max()) + 1); df = df.reindex(ix); df['fr'] = df.fr.fillna(0.0)
        t = ix.values; day = t // 24
        su = sup.reindex(np.arange(day.min(), day.max() + 1)).ffill(limit=3).reindex(day).values
        om = df.oi.values / su                                       # OI / монет в обігу = OI $ / капіталізація
        qv = df.qv.rolling(24).sum().values; c = df.c.values
        TF = TP.feats(s, 2); lo90 = (df.c / df.l.rolling(2160, min_periods=1500).min() - 1).values
        ok = (t >= T_L) & (qv >= 3e6) & np.isfinite(c) & (t <= t.max() - 340)
        h, l, cv, fr = (df[k].values.astype(np.float64) for k in ('h', 'l', 'c', 'fr'))
        lu, ld = liq(df); lr = lu / (ld + 1e-9)
        free = -1
        for i in np.flatnonzero(ok & (np.nan_to_num(om) >= 0.2)):
            if i < free:
                continue
            free = i + 168
            rows.append(dict(s=s, t=int(t[i]), om=om[i], mp=TP_val(TF, 'maxpump90', t[i]), lo=lo90[i], liq=lr[i],
                             r0=long_out(h, l, cv, fr, i, *EX[J[0]]), rA=long_out(h, l, cv, fr, i, *EX[J[1]])))
    D = pd.DataFrame(rows); mid = D.t.median(); D['p'] = np.where(D.t < mid, 2, 3); D['dead'] = D.s.isin(DEAD)
    A = D[(D.mp <= 0.895) & (D.lo >= 0.865)]
    print('монет поза топ-4000 з даними: %d; угод кандидата A на них: %d (%+.2f%% на угоду, стоп 30 / тейк 100%%), на решті: %d (%+.2f%%)'
          % (len(DEAD), A.dead.sum(), A.rA[A.dead].mean() * 100 if A.dead.any() else float('nan'), (~A.dead).sum(), A.rA[~A.dead].mean() * 100))
    print('подій OI/кап >= 0.2 (історична кап.): %d, монет %d' % (len(D), D.s.nunique()))
    for lab, m, col in (('усі події, стоп 50 / без тейка / 14 діб', D.r0 > -9, 'r0'), ('без пампу > +90% за 90 днів', D.mp <= 0.895, 'r0'),
                        ('кандидат A, стоп 50 / без тейка', (D.mp <= 0.895) & (D.lo >= 0.865), 'r0'), ('кандидат A, стоп 30 / тейк 100%', (D.mp <= 0.895) & (D.lo >= 0.865), 'rA'),
                        ('A + карта ліквідацій (L1 у боті)', (D.mp <= 0.895) & (D.lo >= 0.865) & (D.liq > 0.39), 'rA'),
                        ('  те саме, лише мертві/малі монети', (D.mp <= 0.895) & (D.lo >= 0.865) & (D.liq > 0.39) & D.dead, 'rA')):
        x = D[m & D[col].notna()]
        per = ' | '.join('П%d %d угод %+.1f%%' % (p, (x.p == p).sum(), x[col][x.p == p].mean() * 100) for p in (2, 3))
        v = x[col].sort_values()
        print('  %-42s %s | разом %d: %+.2f%%, плюсових %.0f%%, без 5 найкращих %+.2f%%, t по тижнях %.1f' % (lab, per, len(x), v.mean() * 100, (v > 0).mean() * 100, v.iloc[:-5].mean() * 100, tweek(x[col].values, x.t.values)))
    D.to_pickle('/tmp/omh.pkl')


def TP_val(TF, k, t):
    try:
        return float(TF[k].loc[t])
    except Exception:  # noqa: BLE001
        return np.nan


if __name__ == '__main__':
    main()
