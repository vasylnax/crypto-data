"""TIER (HYPOTHESES.md 18.12.2026): рішення Binance про плече й ліміти позицій по монетах — подія й фільтр наших правил.
Події: /tmp/tier/events.json (research/tier_parse.py з гілки bt-ann). ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/tier_run.py [LAG=годин після публікації]"""
import os, sys, json, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S

HZ = (72, 168, 336); MP = '/tmp/tier/mats.npz'; LAG = int(os.environ.get('LAG', '0')); nan = float('nan')
UA = {'tight': 'ЖОРСТКІШЕ', 'loose': "М'ЯКШЕ", 'mixed': 'ЗМІШАНО', 'same': 'БЕЗ ЗМІНИ КРАЇВ'}


def tclu(v, g):
    v = np.asarray(v, float)
    if len(v) < 3: return nan
    q = pd.DataFrame({'v': v - v.mean(), 'g': np.asarray(g)}).groupby('g').v.sum().values
    return v.mean() / max(np.sqrt((q ** 2).sum()) / len(v), 1e-12)


def mats():
    names = S.all_names()
    if os.path.exists(MP):
        z = np.load(MP); return names, int(z['lo']), z['C'], z['OC'], z['OI']
    D = {}; lo, hi = 10 ** 9, 0
    for s in names:
        df = S.load_st(s); df = df.loc[:df.c.last_valid_index()]; D[s] = (int(df.index[0]), df.c.values.astype(np.float32), df.oi.values.astype(np.float32)); lo = min(lo, int(df.index[0])); hi = max(hi, int(df.index[-1]))
    H = hi - lo + 1; N = len(names); C = np.full((N, H), np.nan, np.float32); OI = C.copy(); OC = C.copy(); SH = S.supply_hist(); days = (np.arange(H) + lo) // 24 - 1
    for k, s in enumerate(names):
        t0, c, oi = D[s]; C[k, t0 - lo:t0 - lo + len(c)] = c; OI[k, t0 - lo:t0 - lo + len(c)] = oi
        if s in SH:
            sp = SH[s]; sp = sp[~sp.index.duplicated()].sort_index(); v = sp.reindex(np.arange(days[0], days[-1] + 1)).ffill().values[days - days[0]]
            OC[k] = OI[k] / np.where(v > 0, v, np.nan)
    np.savez(MP, lo=lo, C=C, OC=OC, OI=OI); return names, lo, C, OC, OI


def study(E, AK, AT, names, lo, C, OC, OI, tcol):
    idx = {s: k for k, s in enumerate(names)}; N, H = C.shape; rows = []
    for t, g in E.groupby(tcol):
        i = int(t) - lo + LAG
        if i < 168 or i >= H: continue
        c0 = C[:, i]; r = c0 / C[:, i - 168] - 1; ok = np.isfinite(r) & (c0 > 0)
        if ok.sum() < 50: continue
        dec = np.full(N, -1); dec[ok] = pd.qcut(pd.Series(r[ok]).rank(method='first'), 10, labels=False).values
        oc = OC[:, i]; ter = np.full(N, -1); m = ok & np.isfinite(oc) & (oc > 0)
        if m.sum() >= 30: ter[m] = pd.qcut(pd.Series(oc[m]).rank(method='first'), 3, labels=False).values
        free = ok.copy(); free[AK[np.abs(AT - int(t)) <= 336]] = False
        F = {h: (C[:, i + h] / c0 - 1) if i + h < H else None for h in HZ}
        dOI = (OI[:, i + 72] / np.where(OI[:, i] > 0, OI[:, i], np.nan) - 1) if i + 72 < H else None
        for s, art, d, upd in g[['s', 'art', 'dir', 'upd']].values:
            k = idx.get(s)
            if k is None or not ok[k]: continue
            mt = free & (dec == dec[k]) & (ter == ter[k]); row = dict(s=s, t=int(t), art=art, dir=d, upd=bool(upd), r168=float(r[k]), oc=float(oc[k]), nm=int(mt.sum()))
            for h in HZ:
                f = F[h]
                if f is None or not np.isfinite(f[k]): row.update({'f%d' % h: nan, 'x%d' % h: nan, 'm%d' % h: nan}); continue
                row['f%d' % h] = float(f[k]); row['m%d' % h] = float(f[k] - np.nanmean(f[ok])); row['x%d' % h] = float(f[k] - np.nanmean(f[mt])) if np.isfinite(f[mt]).sum() >= 5 else nan
            row['doi'] = float(dOI[k] - np.nanmedian(dOI[mt])) if dOI is not None and np.isfinite(dOI[k]) and np.isfinite(dOI[mt]).sum() >= 5 else nan
            rows.append(row)
    return pd.DataFrame(rows)


def line(R, lab):
    if not len(R): print('  %-34s подій 0' % lab); return
    out = '  %-34s подій %4d, статей %3d, ріст за 7 діб до події %+6.1f%% |' % (lab, len(R), R.art.nunique(), 100 * R.r168.median())
    for h in HZ:
        q = R.dropna(subset=['x%d' % h])
        out += ' %dд: сама %+5.1f%%, до ринку %+5.2f (t %+4.1f), до зіставлених %+5.2f (t %+4.1f) |' % (h // 24, 100 * q['f%d' % h].mean(), 100 * q['m%d' % h].mean(), tclu(q['m%d' % h], q.art), 100 * q['x%d' % h].mean(), tclu(q['x%d' % h], q.art))
    print(out)


def main():
    names, lo, C, OC, OI = mats(); N, H = C.shape; idx = {s: k for k, s in enumerate(names)}
    E = pd.DataFrame(json.load(open('/tmp/tier/events.json'))); E['h'] = E.t // 3600; E['he'] = (E.teff.fillna(E.t) // 3600).astype(int); E = E.drop_duplicates(['s', 'h', 'dir'])
    print('подій %d, з них монета є в наших даних %d (%d монет); годин у матриці %d (%s … %s), LAG %d' % (len(E), E.s.isin(idx).sum(), E[E.s.isin(idx)].s.nunique(), H, pd.Timestamp(lo * 3600, unit='s').date(), pd.Timestamp((lo + H) * 3600, unit='s').date(), LAG))
    E = E[E.s.isin(idx)]; AK = E.s.map(idx).values; AT = E.h.values
    R = study(E, AK, AT, names, lo, C, OC, OI, 'h'); R.to_pickle('/tmp/tier/R%d.pkl' % LAG)
    print('\n== T1 / T2: після публікації (вхід за закриттям години публікації%s); надлишок = монета мінус порівняння; для шорта добре, коли мінус ==' % (' + %d год' % LAG if LAG else ''))
    for d in ('tight', 'loose', 'mixed', 'same'):
        Q = R[R['dir'] == d]; line(Q, UA[d] + ', усі')
        if d in ('tight', 'loose') and len(Q):
            arts = Q.groupby('art').t.min().sort_values(); half = set(arts.index[:len(arts) // 2])
            line(Q[Q.art.isin(half)], '   перша половина статей'); line(Q[~Q.art.isin(half)], '   друга половина статей'); line(Q[~Q.upd], '   без статей з «updated on»')
            line(Q[Q.r168 > Q.r168.median()], '   ріст до події вищий за медіану'); line(Q[Q.r168 <= Q.r168.median()], '   ріст до події нижчий')
            for nm, lo_, hi_ in (('до 01.11.2024', 0, S.T_Y2), ('01.11.2024–01.11.2025', S.T_Y2, S.T_L), ('останній рік', S.T_L, 10 ** 9)): line(Q[(Q.t >= lo_) & (Q.t < hi_)], '   ' + nm)
    print('\n== T3: OI за 72 год після дати чинності, мінус медіана зіставлених ==')
    R3 = study(E, AK, AT, names, lo, C, OC, OI, 'he')
    for d in ('tight', 'loose'):
        q = R3[(R3['dir'] == d)].dropna(subset=['doi']); print('  %-12s подій %4d: OI відносно зіставлених %+5.1f%% (медіана %+5.1f%%, t %+4.1f); ціна за 72 год до зіставлених %+5.2f%% (t %+4.1f)' % (UA[d], len(q), 100 * q.doi.mean(), 100 * q.doi.median(), tclu(q.doi, q.art), 100 * q.x72.mean(), tclu(q.dropna(subset=['x72']).x72, q.dropna(subset=['x72']).art)))
    # T4: фільтр наших правил
    import rob_run as RB
    Cn = RB.cands(); RB.CFG['LF'] = dict(RB.CFG['LF'], usd=150, slots=16); RB.CFG['PS'] = dict(RB.CFG['PS'], usd=300, slots=10)
    T, _ = RB.run(Cn, RB.PRIO, (), 0); TG = E[E['dir'] == 'tight']; ev = {s: np.sort(g.h.values) for s, g in TG.groupby('s')}; art = {(s, h): a for s, h, a in TG[['s', 'h', 'art']].values}
    print('\n== T4: ЖОРСТКІШЕ як фільтр наших правил (угоди моделі з місцями; на угоду, %) ==')
    for k in RB.PRIO:
        g = T[T.k == k].copy(); side = RB.CFG[k]['side']; pre = np.zeros(len(g), bool); dur = np.full(len(g), -1)
        for j, (s, t, tx) in enumerate(g[['s', 't', 'tx']].values):
            e = ev.get(s)
            if e is None: continue
            pre[j] = bool(((e >= t - 336) & (e <= t)).any()); dd = e[(e > t) & (e < tx)]
            if len(dd): dur[j] = int(dd[0])
        g['pre'] = pre; g['dur'] = dur; tr = g.t.values < S.T_L; a, b = g[pre], g[~pre]
        def mm(q): return '%+6.2f (n %3d)' % (100 * q.r.mean(), len(q)) if len(q) else '   —   (n 0)'
        tt = (a.r.mean() - b.r.mean()) / np.sqrt(a.r.var() / max(len(a), 1) + b.r.var() / max(len(b), 1)) if len(a) > 2 else nan
        out = '  %-3s угод %4d | оголошено за 14 діб ДО входу: навчання %s проти %s; останній рік %s проти %s; увесь період різниця %+5.2f в.п., t %+4.1f' % (k, len(g), mm(g[pre & tr]), mm(g[~pre & tr]), mm(g[pre & ~tr]), mm(g[~pre & ~tr]), 100 * (a.r.mean() - b.r.mean()) if len(a) else nan, tt)
        if k == 'L1': out += '; стопів %.0f%% проти %.0f%%' % (100 * (a.r < -0.25).mean() if len(a) else nan, 100 * (b.r < -0.25).mean())
        print(out)
        d = g[g.dur >= 0]
        if len(d):
            alt = []
            for s, t, te in d[['s', 't', 'dur']].values:
                kk = idx[s]; p0, p1 = C[kk, int(t) - lo], C[kk, int(te) - lo]; alt.append(side * (p1 / p0 - 1) - S.COST if p0 > 0 and p1 > 0 else nan)
            d = d.assign(alt=alt, a=[art[(s, te)] for s, te in d[['s', 'dur']].values]).dropna(subset=['alt']); df_ = d.r - d.alt
            print('        оголошено ПІД ЧАС угоди: %3d угод; тримати далі %+6.2f проти вийти одразу %+6.2f; різниця %+5.2f в.п. (t за статтями %+4.1f); навчання %+5.2f (n %d), останній рік %+5.2f (n %d)%s' % (
                len(d), 100 * d.r.mean(), 100 * d.alt.mean(), 100 * df_.mean(), tclu(df_, d.a), 100 * df_[d.t < S.T_L].mean(), (d.t < S.T_L).sum(), 100 * df_[d.t >= S.T_L].mean(), (d.t >= S.T_L).sum(),
                ('; стопів серед них %.0f%% проти %.0f%% у решти' % (100 * (d.r < -0.25).mean(), 100 * (g[g.dur < 0].r < -0.25).mean())) if k == 'L1' else ''))
        else: print('        оголошено ПІД ЧАС угоди: 0 угод')


if __name__ == '__main__':
    main()
