"""LC (HYPOTHESES.md 11.12.2026): денні ознаки соцактивності LunarCrush (гілка bt-lc → /tmp/lc/lc_hist.json.gz). Значення з індексом d відоме на початок доби d (UTC): ряд зсунуто на добу.
python3 research/lc_feat.py → /tmp/lc/feat.pkl"""
import gzip, json
import numpy as np, pandas as pd

D0, D1 = 19631, 20800
COLS = ['soc_spike', 'post_spike', 'auth_spike', 'soc7', 'sent', 'dsent7', 'hype', 'spamsh', 'galaxy', 'altrank']


def main():
    J = json.load(gzip.open('/tmp/lc/lc_hist.json.gz', 'rt')); out = {}
    for s, v in J.items():
        if not v['t']:
            continue
        A = pd.DataFrame(np.array(v['v'], dtype=float), columns=v['f'], index=(np.array(v['t']) // 86400).astype(int)); A = A[~A.index.duplicated()].sort_index().reindex(range(D0, D1)).shift(1)
        med = lambda x: x.shift(1).rolling(30, min_periods=20).median().where(lambda z: z > 0)
        F = pd.DataFrame(index=A.index)
        F['soc_spike'] = A.interactions / med(A.interactions); F['post_spike'] = A.posts_created / med(A.posts_created); F['auth_spike'] = A.contributors_created / med(A.contributors_created)
        i7 = A.interactions.rolling(7, min_periods=6).sum(); i30 = A.interactions.shift(7).rolling(30, min_periods=20).sum(); F['soc7'] = (i7 / 7) / (i30 / 30).where(lambda z: z > 0)
        F['sent'] = A.sentiment; F['dsent7'] = A.sentiment - A.sentiment.shift(7); F['hype'] = A.social_dominance / A.market_dominance.where(A.market_dominance > 0)
        F['spamsh'] = A.spam / A.posts_active.where(A.posts_active > 0); F['galaxy'] = A.galaxy_score; F['altrank'] = A.alt_rank
        out[s] = F.replace([np.inf, -np.inf], np.nan).astype(np.float32)
    pd.to_pickle({'coin': out, 'mkt': pd.DataFrame(index=range(D0, D1))}, '/tmp/lc/feat.pkl'); A = pd.concat(out.values())
    print('монет', len(out)); print(A.describe(percentiles=[.05, .33, .5, .67, .95]).T[['count', '5%', '33%', '50%', '67%', '95%']].round(3).to_string())


if __name__ == '__main__':
    main()
