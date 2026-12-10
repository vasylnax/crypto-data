"""BY2: сигнал L1 на сумарному OI Binance + Bybit проти одного Binance (останній рік, історична капіталізація). Див. HYPOTHESES.md, BY2."""
import gzip, json, os, subprocess, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
import bth_lib as L, trap_run as TP
import omh_run as O
from oml_run import long_out, tweek
from search_run import T_L


def bybit():
    names = subprocess.check_output(['git', 'ls-tree', '--name-only', 'origin/bot-log', 'botlog/bybit_oi/']).decode().split()
    BY, bad = {}, []
    for n in names:
        s = n.split('/')[-1][:-8]
        if s.startswith('_'):
            continue
        j = json.loads(gzip.decompress(subprocess.check_output(['git', 'show', 'origin/bot-log:' + n])))
        a, b = j.get('bybit_px'), j.get('binance_px')
        if a and b and abs(np.log(a / b)) > np.log(1.2):
            bad.append(s); continue
        if j['oi']:
            BY[s] = pd.Series({int(t) // 3600000: float(v) for t, v in j['oi']}).sort_index()
    return BY, bad


def events(s, t, om, ok, feats):
    rows, free = [], -1
    for i in np.flatnonzero(ok & (np.nan_to_num(om) >= 0.2)):
        if i < free:
            continue
        free = i + 168; rows.append(dict(s=s, t=int(t[i]), om=om[i], **feats(i)))
    return rows


def main():
    SH = O.supply_hist(); BY, bad = bybit()
    print('монет з історичною кап.: %d; з OI Bybit: %d; інші одиниці (лише Binance): %s' % (len(SH), len(BY), bad), flush=True)
    RB, RT = [], []; n_by = 0
    for k, (s, sup) in enumerate(SH.items()):
        try:
            df = L.load('/tmp/bth_local/%s.npz' % s)
        except Exception:  # noqa: BLE001
            continue
        ix = pd.RangeIndex(int(df.index.min()), int(df.index.max()) + 1); df = df.reindex(ix); df['fr'] = df.fr.fillna(0.0)
        t = ix.values; day = t // 24
        su = sup.reindex(np.arange(day.min(), day.max() + 1)).ffill(limit=3).reindex(day).values
        ob = df.oi.values
        yb = BY[s].reindex(t).ffill(limit=3).fillna(0.0).values if s in BY else np.zeros(len(t))
        n_by += s in BY
        om_b, om_t = ob / su, (ob + yb) / su
        qv = df.qv.rolling(24).sum().values; c = df.c.values
        TF = TP.feats(s, 2); lo90 = (df.c / df.l.rolling(2160, min_periods=1500).min() - 1).values
        ok = (t >= T_L) & (qv >= 3e6) & np.isfinite(c) & (t <= t.max() - 340)
        h, l, cv, fr = (df[q].values.astype(np.float64) for q in ('h', 'l', 'c', 'fr'))
        lu, ld = O.liq(df); lr = lu / (ld + 1e-9)
        feats = lambda i: dict(mp=O.TP_val(TF, 'maxpump90', t[i]), lo=lo90[i], liq=lr[i], share=yb[i] / (yb[i] + ob[i]) if ob[i] > 0 else np.nan,
                               rA=long_out(h, l, cv, fr, i, 0.3, 1.0, 336), r30=long_out(h, l, cv, fr, i, 0.3, 1.0, 720))
        RB += events(s, t, om_b, ok, feats); RT += events(s, t, om_t, ok, feats)
        if k % 100 == 0:
            print(k, len(RB), len(RT), flush=True)
    B, T = pd.DataFrame(RB), pd.DataFrame(RT); mid = B.t.median()
    for D in (B, T):
        D['p'] = np.where(D.t < mid, 2, 3); D['L1'] = (D.mp <= 0.895) & (D.lo >= 0.865) & (D.liq > 0.39) & (D.om <= 5)
    print('монет у розрахунку з OI Bybit: %d' % n_by)
    b, tt = B[B.L1], T[T.L1]
    near = lambda x, Y: Y[(Y.s == x.s) & ((Y.t - x.t).abs() <= 168)]
    new = tt[[near(x, b).empty for x in tt.itertuples()]]
    gone = b[[near(x, tt).empty for x in b.itertuples()]]
    early = [(int((near(x, b).t.min() - x.t))) for x in tt.itertuples() if not near(x, b).empty and near(x, b).t.min() > x.t]

    def st(lab, x, col):
        v = x[col].dropna().sort_values()
        if not len(v):
            print('  %-44s 0 угод' % lab); return
        per = ' | '.join('П%d %d: %+.1f%%' % (p, (x.p == p).sum(), x[col][x.p == p].mean() * 100) for p in (2, 3))
        print('  %-44s %3d угод %+6.2f%% на угоду, без 5 найкращих %+6.2f%%, плюсових %2.0f%%, t по тижнях %.1f | %s'
              % (lab, len(v), v.mean() * 100, v.iloc[:-5].mean() * 100 if len(v) > 5 else float('nan'), (v > 0).mean() * 100,
                 tweek(x.loc[v.index, col].values, x.loc[v.index, 't'].values) if len(v) > 5 else float('nan'), per))
    for col, lab in (('rA', 'стоп 30 / тейк 100% / 14 днів'), ('r30', 'стоп 30 / тейк 100% / 30 днів')):
        print(lab)
        st('лише Binance OI (як зараз у боті)', b, col); st('сумарний OI Binance + Bybit', tt, col)
        st('нові події (немає на Binance у межах 7 діб)', new, col); st('зниклі події (є лише на Binance)', gone, col)
    print('подій із сумарним OI, що прийшли раніше за Binance: %d, на скільки годин раніше (медіана): %s' % (len(early), np.median(early) if early else '-'))
    print('нові події: частка Bybit у сумарному OI медіана %.0f%%; OI Binance/кап. медіана %.2f' % (new.share.median() * 100, (new.om * (1 - new.share)).median()) if len(new) else '')
    print(new[['s', 't', 'om', 'share', 'rA', 'r30']].assign(t=pd.to_datetime(new.t * 3600, unit='s')).to_string()[:4000] if len(new) else '')
    pd.to_pickle((B, T), '/tmp/by2.pkl')


if __name__ == '__main__':
    main()
