"""NET (HYPOTHESES.md 12.12.2026): основна мережа монети (CoinGecko) як фільтр для L1, LF, CR, PS, v2. Угоди — з кешу nf_aud.py (/tmp/ws3/cz_aud.pkl), мережі — /tmp/cgx/x_coins.json.gz.
ST_SUP=cg3 python3 research/net_run.py"""
import os, sys, gzip, json, pickle, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S

GR = dict(own='власна мережа', eth='Ethereum', bsc='BNB Chain', sol='Solana', base='Base', multi='на кількох мережах', bnb_eco='категорія «BNB Chain Ecosystem»', alpha='категорія «Binance Alpha Spotlight»')


def coin_groups():
    XC = json.load(gzip.open('/tmp/cgx/x_coins.json.gz')); names = S.all_names(); G = {k: np.full(len(names), np.nan) for k in GR}
    for i, s in enumerate(names):
        v = XC.get(s)
        if not v:
            continue
        cats = v.get('categories') or []; nat = v.get('native'); pl = {a for a, b in (v.get('platforms') or {}).items() if a and b}
        if nat == 'robinhood' or any('tokenized stock' in c.lower() for c in cats):
            continue
        for k, val in (('own', not nat), ('eth', nat == 'ethereum'), ('bsc', nat == 'binance-smart-chain'), ('sol', nat == 'solana'), ('base', nat == 'base'), ('multi', len(pl) > 1), ('bnb_eco', 'BNB Chain Ecosystem' in cats), ('alpha', 'Binance Alpha Spotlight' in cats)):
            G[k][i] = float(val)
    return G


def tdc(r, coin, a, b):
    """Різниця середніх (b − a) і t із групуванням за монетами."""
    u = np.zeros(len(r)); u[a] = -(r[a] - r[a].mean()) / a.sum(); u[b] = (r[b] - r[b].mean()) / b.sum(); U = pd.Series(u).groupby(coin).sum().values
    return r[b].mean() - r[a].mean(), (r[b].mean() - r[a].mean()) / max(np.sqrt((U ** 2).sum()), 1e-12)


if __name__ == '__main__':
    R = pickle.load(open('/tmp/ws3/cz_aud.pkl', 'rb'))['R']; G = coin_groups(); HIT = []
    print('монет із мережею: %d; у групах: %s' % (int(np.isfinite(G['own']).sum()), {GR[k]: int(np.nansum(v)) for k, v in G.items()}))
    for lab, d in R.items():
        r, t, c = d['r'], d['t'], d['c']; disc = t < d['split']; conf = ~disc; print('\n=== %s: угод %d / %d, на угоду %+.2f%% / %+.2f%% ===' % (lab, disc.sum(), conf.sum(), r[disc].mean() * 100, r[conf].mean() * 100))
        for k, nm in GR.items():
            x = G[k][c]; ok = np.isfinite(x); a = ok & (x == 0); b = ok & (x == 1); nb = [(b & p).sum() for p in (disc, conf)]; cb = [len(set(c[b & p])) for p in (disc, conf)]
            if min(nb) < 30 or min(cb) < 8 or min((a & disc).sum(), (a & conf).sum()) < 30:
                print('  %-36s угод %4d / %4d, монет %3d / %3d — замало' % (nm, nb[0], nb[1], cb[0], cb[1])); continue
            dd, td = tdc(r[disc], c[disc], a[disc], b[disc]); dc, tc = tdc(r[conf], c[conf], a[conf], b[conf]); sel = abs(td) >= 2.5 and abs(dd) >= d['thr']; okk = sel and dd * dc > 0 and tc * np.sign(td) >= 2.0 and abs(dc) >= .5 * abs(dd)
            st = lambda m: (r[m] <= -d['stop']).mean() * 100
            print('  %-36s угод %4d / %4d, монет %3d / %3d | у групі %+6.2f%% / %+6.2f%%, решта %+6.2f%% / %+6.2f%% | t %+5.2f / %+5.2f | стопів у групі %2.0f%% / %2.0f%%, решта %2.0f%% / %2.0f%%%s' % (
                nm, nb[0], nb[1], cb[0], cb[1], r[b & disc].mean() * 100, r[b & conf].mean() * 100, r[a & disc].mean() * 100, r[a & conf].mean() * 100, td, tc, st(b & disc), st(b & conf), st(a & disc), st(a & conf),
                '  ← ПІДТВЕРДЖЕНО' if okk else ('  • відбір' if sel else '')))
            if sel:
                HIT.append((lab, k, td, tc, okk))
    print('\nпройшли відбір: %d, підтверджено: %d' % (len(HIT), sum(h[4] for h in HIT)), [(h[0], GR[h[1]]) for h in HIT])
