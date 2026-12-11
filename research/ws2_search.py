"""RR-3 / WS2 (HYPOTHESES.md 11.12.2026): широкий пошук на зшитій панелі. python3 research/ws2_search.py search | test
search — перебір на навчанні (01.11.2023…31.10.2025) і відбір 30 -> /tmp/ws2/sel.pkl; test — одна перевірка відібраних на останньому році."""
import math, os, pickle, sys, time; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
import st_lib as S

OUT = os.environ.get('WS2_OUT', '/tmp/ws2')
QL, QH = (0.10, 0.20, 0.33), (0.67, 0.80, 0.90)
MIN_N, MIN_Y, T_MIN, TOPK, BEAM = 150, 20, 3.0, 30, 150
NEW = [x for x in os.environ.get('WS2_NEW', '').split(',') if x]      # нові ознаки (CGX, LC): /tmp/cgx/feat.pkl, /tmp/lc/feat.pkl; з WS2_NEW шукаю лише правила, де є хоча б одна з них
SEL = os.environ.get('WS2_SEL', 'sel')
NEWFN = {'fdom': "частка ф'ючерсу Binance в обсязі", 'vol_mc': 'обсяг / капіталізація', 'dexsh': 'частка DEX', 'dexchg': 'DEX-обсяг 7д / 30д', 'hold30': 'власники за 30 діб', 'meme': 'мем', 'ai': 'AI', 'depin': 'DePIN', 'l1l2': 'L1/L2',
         'defi': 'DeFi', 'game': 'ігри', 'krsh': 'корейська частка 7д / 30д', 'fng': 'страх/жадібність', 'dfng': 'зміна страху/жадібності за 7 діб', 'soc_spike': 'сплеск взаємодій', 'post_spike': 'сплеск постів',
         'auth_spike': 'сплеск нових авторів', 'soc7': 'взаємодії 7д / 30д', 'sent': 'настрій', 'dsent7': 'зміна настрою за 7 діб', 'hype': 'соцчастка / ринкова частка', 'spamsh': 'частка спаму', 'galaxy': 'galaxy score', 'altrank': 'alt rank'}


def add_new(X, ci, t):
    names = S.all_names(); FT = [pd.read_pickle(f) for f in ('/tmp/cgx/feat.pkl', '/tmp/lc/feat.pkl')]; d = (t // 24).astype(int)
    for f in NEW:
        X[f] = np.full(len(t), np.nan, np.float32)
    o = np.argsort(ci, kind='stable'); cs = ci[o]; st = np.flatnonzero(np.r_[True, cs[1:] != cs[:-1]]); en = np.r_[st[1:], len(o)]
    for a, b in zip(st, en):
        ix = o[a:b]; s = names[int(cs[a])]
        for F in FT:
            T = F['coin'].get(s)
            if T is None:
                continue
            for f in NEW:
                if f in T:
                    X[f][ix] = T[f].reindex(d[ix]).values
    for F in FT:
        for f in NEW:
            if f in F['mkt']:
                X[f] = F['mkt'][f].reindex(d).values.astype(np.float32)
    for f in NEW:
        if f not in S.FEAT:
            S.FEAT.append(f); S.FN[f] = NEWFN.get(f, f)


def load():
    Z = [np.load(OUT + '/p%d.npz' % k) for k in (0, 1)]
    M = np.concatenate([z['M'] for z in Z]); o = np.lexsort((M[:, 1], M[:, 0]))
    X = {k: np.concatenate([z[k] for z in Z])[o] for k in S.FEAT + ['caph', 'tail']}
    OL = np.concatenate([z['OL'] for z in Z])[o]; OS = np.concatenate([z['OS'] for z in Z])[o]; M = M[o]
    return X, OL, OS, M[:, 0].astype(np.int64), M[:, 1].astype(np.int64)


def prep():
    X, OL, OS, ci, t = load(); full = np.isfinite(OL).all(1) & np.isfinite(OS).all(1)
    if NEW:
        add_new(X, ci, t)
    yr = np.where(t < S.T_Y2, 0, np.where(t < S.T_L, 1, 2)); tr = full & (yr < 2); te = full & (yr == 2)
    ut, tix = np.unique(t, return_inverse=True); nT = len(ut); base = {}
    for side, O in ((1, OL), (-1, OS)):
        B = np.zeros((nT, O.shape[1]), np.float32); cnt = np.bincount(tix[full], minlength=nT).astype(np.float32)
        for e in range(O.shape[1]):
            B[:, e] = np.bincount(tix[full], weights=O[full, e], minlength=nT) / np.maximum(cnt, 1)
        base[side] = B
    return X, {1: OL, -1: OS}, ci, t, yr, tr, te, tix, base


def conditions(X, tr):
    C = []; masks = []
    for f in S.FEAT:
        x = X[f]; v = x[tr & np.isfinite(x)]
        if len(v) < 5000:
            continue
        seen = set()
        for q in QL:
            th = float(np.quantile(v, q))
            if ('<=', round(th, 6)) in seen:
                continue
            seen.add(('<=', round(th, 6))); m = np.nan_to_num(x, nan=np.inf) <= th; p = m[tr].mean()
            if 0.005 <= p <= 0.6:
                C.append((f, '<=', th)); masks.append(m)
        for q in QH:
            th = float(np.quantile(v, q))
            if ('>=', round(th, 6)) in seen:
                continue
            seen.add(('>=', round(th, 6))); m = np.nan_to_num(x, nan=-np.inf) >= th; p = m[tr].mean()
            if 0.005 <= p <= 0.6:
                C.append((f, '>=', th)); masks.append(m)
    return C, np.array(masks)


def stats(idx, O, B, tix, yr, t, days):
    """Усі виходи одразу для входів idx: n, середнє, по роках, надлишок, t надлишку по тижнях."""
    A = O[idx]; Xc = A - B[tix[idx]]; y = yr[idx]; n = len(idx)
    m = A.mean(0); x = Xc.mean(0); out = dict(n=n, m=m, x=x)
    for k in (0, 1, 2):
        q = y == k; out['n%d' % k] = int(q.sum())
        if q.any():
            out['m%d' % k] = A[q].mean(0); out['x%d' % k] = Xc[q].mean(0)
        else:
            out['m%d' % k] = np.full(A.shape[1], np.nan); out['x%d' % k] = np.full(A.shape[1], np.nan)
    w = t[idx] // 168; o = np.argsort(w, kind='stable'); ws = w[o]; st = np.flatnonzero(np.r_[True, ws[1:] != ws[:-1]])
    if len(st) > 2:
        Sx = np.add.reduceat(Xc[o], st, axis=0); sd = Sx.std(0, ddof=1); out['tx'] = np.where(sd > 0, Sx.mean(0) / (sd / math.sqrt(len(st))), 0.0)
        Sm = np.add.reduceat(A[o], st, axis=0); sd = Sm.std(0, ddof=1); out['tm'] = np.where(sd > 0, Sm.mean(0) / (sd / math.sqrt(len(st))), 0.0)
    else:
        out['tx'] = np.zeros(A.shape[1]); out['tm'] = np.zeros(A.shape[1])
    return out


def passes(s, days):
    return ((s['m'] >= 0.01) & (s['m'] >= 0.0025 * days) & (s['m0'] > 0) & (s['m1'] > 0) & (s['x0'] > 0) & (s['x1'] > 0) & (s['tx'] >= T_MIN)) if (s['n'] >= MIN_N and s['n0'] >= MIN_Y and s['n1'] >= MIN_Y) else None


def search():
    t0 = time.time(); X, O, ci, t, yr, tr, te, tix, base = prep(); C, MK = conditions(X, tr); nC = len(C)
    print('рядків %d (навчання %d, перевірка %d), умов %d, %d с' % (len(t), tr.sum(), te.sum(), nC, time.time() - t0), flush=True)
    MT = MK & tr[None, :]; days = {1: S.exit_days(1), -1: S.exit_days(-1)}; res = []; allp = {1: [], -1: []}; cnt = dict(eval=0, combos=0, passed=0)

    def ev(rule, m):
        if NEW and not any(C[a][0] in NEW for a in rule):
            return
        idx = np.flatnonzero(m)
        if len(idx) < MIN_N:
            return
        idx = S.dedup_rows(ci, t, idx, 168)
        if len(idx) < MIN_N:
            return
        cnt['eval'] += 1
        for side in (1, -1):
            s = stats(idx, O[side], base[side], tix, yr, t, days[side]); cnt['combos'] += O[side].shape[1]
            if s['n0'] < MIN_Y or s['n1'] < MIN_Y:
                continue
            e_all = int(np.argmax(np.where(s['m'] > 0, s['tx'], -9))); allp[side].append((float(s['tx'][e_all]), rule, len(idx)))
            ok = passes(s, days[side])
            if ok is None or not ok.any():
                continue
            cnt['passed'] += int(ok.sum()); e = int(np.argmax(np.where(ok, s['tx'], -9)))
            res.append(dict(rule=rule, side=side, e=e, n=s['n'], n0=s['n0'], n1=s['n1'], m=float(s['m'][e]), m0=float(s['m0'][e]), m1=float(s['m1'][e]), x=float(s['x'][e]),
                            x0=float(s['x0'][e]), x1=float(s['x1'][e]), tx=float(s['tx'][e]), tm=float(s['tm'][e]), nexits=int(ok.sum())))

    for a in range(nC):
        ev((a,), MT[a])
    print('одиночні: %d правил пройшли, %d с' % (len(res), time.time() - t0), flush=True)
    for a in range(nC):
        for b in range(a + 1, nC):
            if C[a][0] == C[b][0]:
                continue
            ev((a, b), MT[a] & MT[b])
        if a % 20 == 0:
            print('пари', a, nC, len(res), cnt, round(time.time() - t0), 'с', flush=True)
    npair = len(res); beam = {}
    for side in (1, -1):
        prs = sorted([p for p in allp[side] if len(p[1]) == 2], key=lambda p: -p[0])[:BEAM]
        for _, r, _n in prs:
            beam[r] = 1
    print('пари: %d правил-боків пройшли; у промінь %d пар; %d с' % (npair, len(beam), time.time() - t0), flush=True)
    done = set()
    for k, (a, b) in enumerate(beam):
        mab = MT[a] & MT[b]
        for c in range(nC):
            if C[c][0] in (C[a][0], C[b][0]):
                continue
            r = tuple(sorted((a, b, c)))
            if r in done:
                continue
            done.add(r); ev(r, mab & MT[c])
        if k % 30 == 0:
            print('трійки', k, len(beam), len(res), cnt, round(time.time() - t0), 'с', flush=True)
    R = pd.DataFrame(res).sort_values('tx', ascending=False).reset_index(drop=True)
    print('усього пройшли відбір на навчанні: %d правил-боків (одиночні+пари %d, трійки %d); комбінацій перевірено %d; комбінацій-виходів пройшло %d' % (len(R), npair, len(R) - npair, cnt['combos'], cnt['passed']), flush=True)
    sel = []; sets = []; firstc = {}
    for r in R.itertuples():
        f0 = C[r.rule[0]][0]
        if firstc.get(f0, 0) >= 10:
            continue
        m = MT[r.rule[0]].copy()
        for a in r.rule[1:]:
            m &= MT[a]
        idx = set(S.dedup_rows(ci, t, np.flatnonzero(m), 168).tolist())
        if any(len(idx & q) > 0.5 * min(len(idx), len(q)) for q in sets):
            continue
        sel.append(r._asdict()); sets.append(idx); firstc[f0] = firstc.get(f0, 0) + 1
        if len(sel) >= TOPK:
            break
    pickle.dump(dict(C=C, R=R, sel=sel, cnt=cnt), open(OUT + '/%s.pkl' % SEL, 'wb'))
    show(sel, C); print('готово', round(time.time() - t0), 'с')


def rname(rule, C):
    return ' & '.join('%s %s %.4g' % (S.FN[C[a][0]], C[a][1], C[a][2]) for a in rule)


def show(sel, C):
    print('\nВідібрано на навчанні: %d' % len(sel))
    for k, r in enumerate(sel):
        nm = S.exit_names(r['side'])[r['e']]
        print('%2d. %s | %s | %s | n %d (%d/%d) | на угоду %+.2f%% (роки %+.2f / %+.2f) | надлишок %+.2f в.п. (%+.2f / %+.2f), t %.1f'
              % (k + 1, 'ЛОНГ' if r['side'] > 0 else 'ШОРТ', rname(r['rule'], C), nm, r['n'], r['n0'], r['n1'], r['m'] * 100, r['m0'] * 100, r['m1'] * 100, r['x'] * 100, r['x0'] * 100, r['x1'] * 100, r['tx']))


def test():
    P = pickle.load(open(OUT + '/%s.pkl' % SEL, 'rb')); C, sel = P['C'], P['sel']; X, O, ci, t, yr, tr, te, tix, base = prep()
    tmid = int(np.median(np.unique(t[te]))); out = []
    print('перевірка: %s … %s, середина %s' % tuple(pd.to_datetime(np.array([t[te].min(), t[te].max(), tmid]) * 3600, unit='s').strftime('%d.%m.%Y')))
    for k, r in enumerate(sel):
        m = te.copy()
        for a in r['rule']:
            f, op, th = C[a]; x = X[f]; m &= (np.nan_to_num(x, nan=np.inf) <= th) if op == '<=' else (np.nan_to_num(x, nan=-np.inf) >= th)
        idx = S.dedup_rows(ci, t, np.flatnonzero(m), 168); side, e = r['side'], r['e']; v = O[side][idx, e].astype(float); x = v - base[side][tix[idx], e]
        n = len(v); h1 = v[t[idx] < tmid]; h2 = v[t[idx] >= tmid]
        st = dict(n=n, m=v.mean() if n else np.nan, x=x.mean() if n else np.nan, tx=S.tweek(x, t[idx]) if n > 5 else np.nan, tm=S.tweek(v, t[idx]) if n > 5 else np.nan,
                  h1=h1.mean() if len(h1) else np.nan, h2=h2.mean() if len(h2) else np.nan, w5=np.sort(v)[:-5].mean() if n > 5 else np.nan, win=(v > 0).mean() if n else np.nan,
                  wk=n / ((t[te].max() - t[te].min()) / 168))
        ok = n >= 60 and st['m'] >= 0.01 and st['x'] > 0 and st['tx'] >= 2 and st['h1'] > 0 and st['h2'] > 0 and st['w5'] > 0
        out.append(dict(r, **{'T_' + a: b for a, b in st.items()}, ok=ok, idx=idx))
        print('%2d. %s | %s | %s\n      навчання: n %d, %+.2f%%, надлишок %+.2f (t %.1f) | ПЕРЕВІРКА: n %d (%.1f/тиж), %+.2f%% на угоду, надлишок %+.2f в.п. (t %.1f), половини %+.2f / %+.2f, без 5 найкращих %+.2f%%, плюсових %.0f%% → %s'
              % (k + 1, 'ЛОНГ' if side > 0 else 'ШОРТ', rname(r['rule'], C), S.exit_names(side)[e], r['n'], r['m'] * 100, r['x'] * 100, r['tx'], n, st['wk'], st['m'] * 100, st['x'] * 100, st['tx'],
                 st['h1'] * 100, st['h2'] * 100, st['w5'] * 100, st['win'] * 100, 'ЗАРАХОВАНО' if ok else 'ні'))
    print('\nзараховано %d із %d' % (sum(o['ok'] for o in out), len(out)))
    pickle.dump(out, open(OUT + '/%s.pkl' % ('test' if SEL == 'sel' else SEL + '_test'), 'wb'))


if __name__ == '__main__':
    {'search': search, 'test': test}[sys.argv[1]]()
