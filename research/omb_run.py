"""OMB (HYPOTHESES.md 10.12.2026): другий фільтр для лонгу «OI/кап >= 0.2 і без пампу > +90% за 90 днів», умова сталості по трьох періодах."""
import itertools, math, os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
import search_run as S, trap_run as T
from oml_run import tweek


def load():
    D = pd.read_pickle('/tmp/omf_events.pkl'); cache = {}; vals = []
    for r in D.itertuples():
        k = (r.s, r.yi)
        if k not in cache:
            cache[k] = T.feats(*k)
        F = cache[k]; vals.append(F.loc[r.t].to_dict() if r.t in F.index else {})
    D = pd.concat([D.reset_index(drop=True), pd.DataFrame(vals)], axis=1)
    B = D[D.dhi90.notna() & (D.maxpump90 <= 0.895)].copy()
    mid = B[B.yi == 2].t.median()
    B['p'] = np.where(B.yi == 0, 0, np.where(B.yi == 1, 1, np.where(B.t < mid, 2, 3)))
    return B


NM = dict(S.FN, om='OI/кап', dhi30='від максимуму 30 днів', dhi90='від максимуму 90 днів', npump90='пампів >= +50% за 90 днів')


def cn(c):
    return '%s %s %.3g' % (NM.get(c[0], c[0]), '≤' if c[1] == '<=' else '≥', c[2])


def check(B, m):
    out = {}; ok = True
    for p in (1, 2, 3):
        x = B[B.p == p]; mm = m[B.p == p]
        a = x.r[mm]; base = x.r.mean()
        out[p] = (len(a), a.mean() * 100 if len(a) else np.nan, base * 100)
        if len(a) < 50 or a.mean() * 100 < base * 100 + 2:
            ok = False
    q = B[B.p >= 1]; mm = m[B.p >= 1]; a, b = q.r[mm], q.r[~mm]
    se = math.sqrt(a.var() / max(len(a), 2) + b.var() / max(len(b), 2)); td = (a.mean() - b.mean()) / se if se > 0 and len(b) > 10 else np.nan
    return ok and td >= 3, td, out, (B[(B.p == 0) & m].r.mean() * 100 if ((B.p == 0) & m).sum() else np.nan, int(((B.p == 0) & m).sum()))


def main():
    B = load()
    print('база: подій %d; по періодах: %s' % (len(B), '; '.join('П%d %d подій %+.2f%%' % (p, (B.p == p).sum(), B.r[B.p == p].mean() * 100) for p in (0, 1, 2, 3))))
    feats = S.FEAT + ['om', 'dhi30', 'dhi90', 'npump90']; C = []
    for f in feats:
        x = B[f].dropna()
        if len(x) < 300 or x.nunique() < 5:
            continue
        for q in sorted(set(np.round(x.quantile([0.2, 0.33, 0.67, 0.8]).values, 6))):
            C += [(f, '<=', float(q)), (f, '>=', float(q))]
    mk = lambda c: ((B[c[0]] <= c[2]) if c[1] == '<=' else (B[c[0]] >= c[2])).fillna(False).values
    res = []
    for c in C:
        ok, td, out, y0 = check(B, mk(c)); res.append((ok, td, c, out, y0))
    res.sort(key=lambda r: -(r[1] if r[1] == r[1] else -99))
    print('\nОДНА УМОВА — пройшли %d із %d; найкращі за t:' % (sum(r[0] for r in res), len(res)))
    for ok, td, c, out, y0 in res[:15]:
        print('  %s %-42s t %+.1f | %s | (П0 %d угод %+.1f%%)' % ('✔' if ok else ' ', cn(c), td, ' '.join('П%d %d: %+.1f%% (база %+.1f)' % (p, *out[p]) for p in (1, 2, 3)), y0[1], y0[0]))
    good = [r[2] for r in res if r[0]]
    if len(good) >= 2:
        pr = []
        for a, b in itertools.combinations(good, 2):
            if a[0] == b[0]:
                continue
            ok, td, out, y0 = check(B, mk(a) & mk(b)); pr.append((ok, td, a, b, out, y0))
        pr.sort(key=lambda r: -(r[1] if r[1] == r[1] else -99))
        print('\nПАРИ з тих, що пройшли — пройшли %d із %d; найкращі:' % (sum(r[0] for r in pr), len(pr)))
        for ok, td, a, b, out, y0 in pr[:8]:
            print('  %s %s & %s: t %+.1f | %s' % ('✔' if ok else ' ', cn(a), cn(b), td, ' '.join('П%d %d: %+.1f%%' % (p, out[p][0], out[p][1]) for p in (1, 2, 3))))
    B.to_pickle('/tmp/omb_base.pkl')


if __name__ == '__main__':
    main()
