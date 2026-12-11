"""ANN (HYPOTHESES.md 11.12.2026): оголошення Binance як події. Дані: гілка bt-tg-binance_announcements → /tmp/tg/ba.gz. ST_SUP=cg3 python3 research/ann_run.py"""
import os, sys, re, gzip, json, calendar, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S

HZ = (4, 24, 72, 168)


def tclu(v, g):
    q = pd.DataFrame({'v': v - v.mean(), 'g': g}).groupby('g').v.sum().values
    return v.mean() / max(np.sqrt((q ** 2).sum()) / len(v), 1e-12)


def tickers(title, body):
    """Тикери з заголовка: у дужках (XXX) або списком після Include / Delist / for."""
    out = re.findall(r'\(([A-Z0-9]{2,12})\)', title)
    m = re.search(r'(?:Include|Will Delist|Seed Tag for|Remove the Seed Tag for)\s+([A-Z0-9,&\s]+?)(?:\s+on\s+\d|,\s*Remove|$)', title)
    if m:
        out += re.findall(r'[A-Z0-9]{2,12}', m.group(1))
    return list(dict.fromkeys(out))


def main():
    P = json.load(gzip.open('/tmp/tg/ba.gz', 'rt')); names = S.all_names(); base = {}
    for n in names:
        b = n[:-4]; base[b] = n; base[re.sub(r'^(1000000|1000|1M)', '', b)] = n
    ev = []
    for pid, ts, views, txt in P:
        if not ts or not txt:
            continue
        title = str(txt).split('\n')[0].strip(); tl = title.lower(); t = calendar.timegm(pd.Timestamp(ts).timetuple()) // 3600; kinds = []
        if 'monitoring tag to include' in tl:
            kinds.append(('а Monitoring додано', re.split(r',\s*Remove', title)[0]))
            if 'remove the seed tag for' in tl:
                kinds.append(('д Seed знято', 'Remove the Seed Tag for' + title.split('Remove the Seed Tag for')[1]))
        elif 'remove the seed tag' in tl or 'remove seed tag' in tl:
            kinds.append(('д Seed знято', title))
        elif tl.startswith('binance will delist') and 'margin' not in tl:
            kinds.append(('б делістинг споту', title))
        elif tl.startswith('binance will list') and '(' in title:
            kinds.append(('в лістинг на споті', title))
        elif tl.startswith('binance will add') and 'earn' in tl and '(' in title:
            kinds.append(('г Earn/Margin', title))
        elif 'alpha trading competition' in tl and '(' in title:
            kinds.append(('ґ змагання Alpha', title))
        for k, tt in kinds:
            for tk in tickers(tt, txt):
                if tk in base:
                    ev.append((k, base[tk], t, pid))
    E = pd.DataFrame(ev, columns=['k', 's', 't', 'pid']).drop_duplicates(['k', 's', 't']); print('подій за типами (монета з фʼючерсом у нашому списку):', E.k.value_counts().to_dict())
    acc = {h: [] for h in HZ}; rows = []; need = E.groupby('s')
    for s in names:
        df = S.load_st(s); df = df.loc[:df.c.last_valid_index()]; c = df.c.values; n = len(c); g = df.index.values; t0 = int(g[0]); F = {}
        for h in HZ:
            f = np.full(n, np.nan); f[:n - h] = c[h:] / c[:n - h] - 1; F[h] = f; ok = np.isfinite(f); acc[h].append(pd.Series(f[ok].astype(np.float32), index=g[ok]))
        if s in need.groups:
            for k, t, pid in need.get_group(s)[['k', 't', 'pid']].values:
                i = int(t) - t0
                if i < 2 or i >= n or not (c[i] > 0) or not (c[i - 1] > 0):
                    continue
                rows.append((k, s, int(t), pid, i, c[i] / c[i - 1] - 1) + tuple(F[h][i] for h in HZ))
    R = pd.DataFrame(rows, columns=['k', 's', 't', 'pid', 'age', 'r0'] + ['f%d' % h for h in HZ]); M = {h: pd.concat(acc[h]).groupby(level=0).mean() for h in HZ}
    for h in HZ:
        R['x%d' % h] = R['f%d' % h] - M[h].reindex(R.t.values).values
    R = R[~((R.k == 'в лістинг на споті') & (R.age < 168))]                  # (в): ф'ючерс уже торгується >= 7 діб
    hyp = {'а Monitoring додано': -1, 'б делістинг споту': -1, 'в лістинг на споті': -1, 'д Seed знято': 1}
    for k, g in R.groupby('k'):
        g = g.sort_values('t').reset_index(drop=True); half = len(g) // 2; print('\n%s: %d монето-подій, %d постів, %s … %s; реакція в годину оголошення %+.2f%% (медіана %+.2f%%)' % (
            k, len(g), g.pid.nunique(), pd.Timestamp(g.t.min() * 3600, unit='s').date(), pd.Timestamp(g.t.max() * 3600, unit='s').date(), g.r0.mean() * 100, g.r0.median() * 100)); res = {}
        for h in HZ:
            v = g['x%d' % h].dropna(); a = g.loc[v.index]; t = tclu(v.values, a.pid.values); h1 = v[v.index < half].mean(); h2 = v[v.index >= half].mean(); res[h] = (v.mean(), t, h1, h2, len(v))
            print('   %3d год: надлишок %+6.2f%% (t %+.1f) | половини %+6.2f%% / %+6.2f%% | сирий рух %+6.2f%% | у мінусі %2.0f%% | n %d' % (h, v.mean() * 100, t, h1 * 100, h2 * 100, g['f%d' % h].mean() * 100, (v < 0).mean() * 100, len(v)))
        ok = False
        for h, thr in ((72, .02), (168, .03)):
            m, t, h1, h2, n_ = res[h]; d = hyp.get(k, np.sign(h1) if np.isfinite(h1) else 0); ok |= bool(n_ >= 40 and abs(m) >= thr and d * t >= 3 and d * h1 > 0 and d * h2 > 0)
        print('   Критерій:', 'ЗАРАХОВАНО' if ok else 'не пройдено')
    R.to_pickle('/tmp/ws3/ann_ev.pkl')


if __name__ == '__main__':
    assert S.CG3; main()
