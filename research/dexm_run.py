"""DEXM (HYPOTHESES.md 11.12.2026): ціна на DEX випереджає ф'ючерс Binance на п'ятихвилинках.
Дані: bt-cgdm-0..7 → /tmp/cgdm/dexm_k.json.gz; bt-k5-0..11 → /tmp/k5/k5_k.npz. python3 research/dexm_run.py"""
import glob, gzip, json
import numpy as np, pandas as pd

HZ = (3, 12, 48); COST = 0.0025


def tday(v, t):
    q = pd.DataFrame({'v': v - v.mean(), 'g': t // 288}).groupby('g').v.sum().values
    return v.mean() / max(np.sqrt((q ** 2).sum()) / len(v), 1e-12)


def main():
    K = {}
    for p in sorted(glob.glob('/tmp/k5/k5_*.npz')):
        z = np.load(p)
        for k in z.files:
            if k.endswith('__c'):
                s = k[:-3]; K[s] = (int(z[s + '__t0']), z[k].astype(np.float64))
    ev = []; ncoin = 0
    for p in sorted(glob.glob('/tmp/cgdm/dexm_*.json.gz')):
        for s, v in json.load(gzip.open(p, 'rt')).items():
            if s not in K or len(v['t']) < 500:
                continue
            t0, cb = K[s]; n = len(cb); ix = np.array(v['t'], np.int64) // 300 - t0; ok = (ix >= 0) & (ix < n)
            if ok.sum() < 500:
                continue
            ncoin += 1; pd_ = np.full(n, np.nan); vd = np.zeros(n); pd_[ix[ok]] = np.array(v['c'], float)[ok]; np.add.at(vd, ix[ok], np.array(v['v'], float)[ok])
            pf = pd.Series(pd_).ffill(limit=2).values; v15 = pd.Series(vd).rolling(3).sum().values
            dd = np.full(n, np.nan); db = np.full(n, np.nan); dd[3:] = pf[3:] / pf[:-3] - 1; db[3:] = cb[3:] / cb[:-3] - 1
            for side, m in ((-1, (dd <= -.03) & (db >= -.01)), (1, (dd >= .03) & (db <= .01))):
                last = -10 ** 9
                for k in np.flatnonzero(m & (v15 >= 2e4) & np.isfinite(db)):
                    e = k + 1
                    if k - last < 48 or e + 48 >= n or not (cb[e] > 0):
                        continue
                    last = k; ev.append((side, s, t0 + e, dd[k], db[k], v15[k], cb[e] / cb[k] - 1) + tuple(side * (cb[e + h] / cb[e] - 1) if cb[e + h] > 0 else np.nan for h in HZ))
    E = pd.DataFrame(ev, columns=['side', 's', 't', 'dd', 'db', 'v15', 'lag'] + ['r%d' % h for h in HZ]); mid = (E.t.min() + E.t.max()) // 2; E['h2'] = E.t >= mid
    print('монет із обома рядами: %d; подій %d; період %s … %s' % (ncoin, len(E), pd.Timestamp(E.t.min() * 300, unit='s').date(), pd.Timestamp(E.t.max() * 300, unit='s').date())); hits = []
    for side, lab in ((-1, 'ПРОДАЖ на DEX → шорт фʼючерсу'), (1, 'КУПІВЛЯ на DEX → лонг фʼючерсу')):
        g = E[E.side == side]; a = g[~g.h2]; b = g[g.h2]; ok = False
        print('\n%s: подій %d / %d, монет %d; DEX за 15 хв у середньому %+.1f%%, фʼючерс %+.2f%%; за пʼять хвилин очікування фʼючерс пройшов %+.2f%% (у бік угоди %+.2f%%)' % (lab, len(a), len(b), g.s.nunique(), g.dd.mean() * 100, g.db.mean() * 100, g.lag.mean() * 100, side * g.lag.mean() * 100))
        for h, nm in ((3, '15 хв'), (12, '1 год'), (48, '4 год')):
            v = g['r%d' % h].dropna(); t = tday(v.values, g.loc[v.index].t.values); ma, mb = a['r%d' % h].mean(), b['r%d' % h].mean()
            hit = h > 3 and min(len(a), len(b)) >= 200 and ma - COST > 0 and mb - COST > 0 and t >= 3; ok |= hit
            print('   %-5s: рух у бік угоди %+5.2f / %+5.2f%% (t %+.1f) | після витрат %+5.2f / %+5.2f%% | у плюсі %2.0f%%%s' % (nm, ma * 100, mb * 100, t, (ma - COST) * 100, (mb - COST) * 100, (v > 0).mean() * 100, '  ← умова виконана' if hit else ''))
        for q, nm in ((g[g.v15 >= 1e5], 'обсяг DEX >= $100 тис.'), (g[g.dd.abs() >= .06], 'рух DEX >= 6%')):
            if len(q) >= 40:
                print('      %-24s n %4d: 15 хв %+5.2f%%, 1 год %+5.2f%%, 4 год %+5.2f%%' % (nm, len(q), q.r3.mean() * 100, q.r12.mean() * 100, q.r48.mean() * 100))
        if ok:
            hits.append(lab)
    print('\nЗараховано:', hits or 'нічого')


if __name__ == '__main__':
    main()
