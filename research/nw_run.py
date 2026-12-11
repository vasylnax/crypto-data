"""NW (HYPOTHESES.md 11.12.2026): згадки монети в новинних каналах Telegram. Дані: гілки bt-tg-<канал> → /tmp/tg/<канал>.gz. ST_SUP=cg3 python3 research/nw_run.py"""
import os, sys, re, gzip, json, calendar, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S

NEWS = ('bwenews', 'TreeNewsFeed', 'WatcherGuru', 'CryptoRankNews', 'cointelegraph', 'infinityhedge', 'news_crypto', 'unfolded', 'wublockchainenglish'); SIG = 'binancekillers'
SKIP = {'BTC', 'ETH', 'SOL', 'XRP', 'BNB', 'DOGE'}; HZ = (4, 24, 72)
PAT = re.compile(r'(?:[$#]([A-Za-z0-9]{2,12})\b|\(([A-Z0-9]{2,12})\)|\b([A-Z0-9]{2,12})\s?/\s?USDT\b|\b([A-Z0-9]{2,12})USDT\b)')


def tclu(v, t):
    q = pd.DataFrame({'v': v - v.mean(), 'g': t // 168}).groupby('g').v.sum().values
    return v.mean() / max(np.sqrt((q ** 2).sum()) / len(v), 1e-12)


def mentions(ch, base):
    out = []
    for pid, ts, views, txt in json.load(gzip.open('/tmp/tg/%s.gz' % ch, 'rt')):
        if not ts or not txt:
            continue
        t = calendar.timegm(pd.Timestamp(ts).timetuple()) // 3600; seen = set()
        for m in PAT.finditer(str(txt)):
            tk = next(x for x in m.groups() if x).upper()
            if tk in base and tk not in SKIP and tk not in seen:
                seen.add(tk); out.append((base[tk], t, ch))
    return out


def main():
    names = S.all_names(); base = {}
    for n in names:
        b = n[:-4]; base[b] = n; base[re.sub(r'^(1000000|1000|1M)', '', b)] = n
    M = pd.DataFrame([x for ch in NEWS for x in mentions(ch, base)], columns=['s', 't', 'ch']).drop_duplicates().sort_values('t'); K = pd.DataFrame(mentions(SIG, base), columns=['s', 't', 'ch']).sort_values('t')
    print('згадок у новинних каналах: %d (монет %d); по каналах: %s; binancekillers: %d' % (len(M), M.s.nunique(), M.ch.value_counts().to_dict(), len(K)))
    ev = []
    for s, g in M.groupby('s'):
        t = g.t.values; ch = g.ch.values; lastB = -10 ** 9
        for i in range(len(t)):
            if i == 0 or t[i] - t[i - 1] >= 14 * 24:
                ev.append(('A перша згадка після 14 діб тиші', s, int(t[i])))
            w = (t <= t[i]) & (t > t[i] - 24); prev = ((t <= t[i] - 24) & (t > t[i] - 192)).sum()
            if w.sum() >= 3 and len(set(ch[w])) >= 2 and prev <= 1 and t[i] - lastB >= 168:
                lastB = t[i]; ev.append(('B сплеск: 3+ пости за добу у 2+ каналах', s, int(t[i])))
    for s, g in K.groupby('s'):
        last = -10 ** 9
        for t in g.t.values:
            if t - last >= 72:
                last = t; ev.append(('C пост binancekillers', s, int(t)))
    E = pd.DataFrame(ev, columns=['k', 's', 't']); acc = {h: [] for h in HZ}; rows = []; need = E.groupby('s')
    for s in names:
        df = S.load_st(s); df = df.loc[:df.c.last_valid_index()]; c = df.c.values; n = len(c); g = df.index.values; t0 = int(g[0]); F = {}
        for h in HZ:
            f = np.full(n, np.nan)
            if n > h:
                f[:n - h] = c[h:] / c[:n - h] - 1
            F[h] = f; ok = np.isfinite(f); acc[h].append(pd.Series(f[ok].astype(np.float32), index=g[ok]))
        if s in need.groups:
            for k, t in need.get_group(s)[['k', 't']].values:
                i = int(t) - t0
                if i < 25 or i >= n or not (c[i] > 0) or not (c[i - 24] > 0):
                    continue
                rows.append((k, s, int(t), c[i] / c[i - 24] - 1) + tuple(F[h][i] for h in HZ))
    R = pd.DataFrame(rows, columns=['k', 's', 't', 'pre24'] + ['f%d' % h for h in HZ]); MK = {h: pd.concat(acc[h]).groupby(level=0).mean() for h in HZ}; hits = []
    for h in HZ:
        R['x%d' % h] = R['f%d' % h] - MK[h].reindex(R.t.values).values
    for k, g in R.groupby('k'):
        te = g.t >= S.T_L; print('\n%s: подій %d (навчання %d, останній рік %d), монет %d; рух за 24 год ДО поста: середній %+.1f%%, медіана %+.1f%%' % (k, len(g), (~te).sum(), te.sum(), g.s.nunique(), g.pre24.mean() * 100, g.pre24.median() * 100))
        for h in HZ:
            v = g['x%d' % h]; ok = v.notna(); a = v[ok & ~te]; b = v[ok & te]; t = tclu(v[ok].values, g.t[ok].values); thr = {24: .015, 72: .02}.get(h)
            hit = bool(thr and len(a) >= 100 and len(b) >= 100 and a.mean() * b.mean() > 0 and min(abs(a.mean()), abs(b.mean())) >= thr and abs(t) >= 3)
            print('   %2d год: надлишок %+6.2f%% / %+6.2f%% (t %+.1f) | у плюсі %2.0f%% / %2.0f%% | n %d / %d%s' % (h, a.mean() * 100, b.mean() * 100, t, (a > 0).mean() * 100, (b > 0).mean() * 100, len(a), len(b), '  ← ЗАРАХОВАНО' if hit else ''))
            if hit:
                hits.append((k, h))
        for lab, m in (('до поста росла > +10%', g.pre24 > .1), ('−10…+10%', g.pre24.abs() <= .1), ('падала > 10%', g.pre24 < -.1)):
            q = g[m]
            if len(q) >= 30:
                print('      %-24s n %4d: надлишок 24 год %+6.2f%%, 72 год %+6.2f%%' % (lab, len(q), q.x24.mean() * 100, q.x72.mean() * 100))
    print('\nЗараховано:', hits or 'нічого'); R.to_pickle('/tmp/ws3/nw_ev.pkl')


if __name__ == '__main__':
    assert S.CG3; main()
