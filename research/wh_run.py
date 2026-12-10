"""WH (HYPOTHESES.md 10.12.2026): потоки на біржі / з бірж (Arkham) перед входом у лонг OML."""
import gzip, json, math, os, subprocess, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd
from oml_run import EX


def flows():
    J = json.loads(gzip.decompress(subprocess.check_output(['git', 'show', 'origin/bt-ark:flows.json.gz'])))['tokens']; F = {}
    for s, v in J.items():
        d = {}
        for ch, rows in (v.get('flows') or {}).items():
            for day, a, b in rows:
                x = d.setdefault(day, [0.0, 0.0]); x[0] += a or 0; x[1] += b or 0
        if d:
            S = pd.DataFrame(d, index=['inn', 'out']).T; S.index = pd.to_datetime(S.index); F[s] = S.sort_index()
    return F


def feat(F, s, t):
    S = F.get(s)
    if S is None:
        return np.nan, np.nan
    day = pd.to_datetime(t * 3600, unit='s').normalize()
    out = []
    for n in (7, 30):
        w = S[(S.index < day) & (S.index >= day - pd.Timedelta(days=n))]
        if len(w) < n * 0.7:
            out.append(np.nan); continue
        tot = w.inn.sum() + w.out.sum(); out.append((w.inn.sum() - w.out.sum()) / tot if tot > 0 else np.nan)
    return tuple(out)


def run(label, R):
    print('\n%s: угод %d, з потоками %d' % (label, len(R), R.f7.notna().sum()))
    for f in ('f7', 'f30'):
        ok = True; parts = []
        for p in (2, 3):
            x = R[(R.p == p) & R[f].notna()]; a, b = x.r[x[f] < 0], x.r[x[f] > 0]
            parts.append('П%d: виводили %d угод %+.1f%% | заводили %d угод %+.1f%%' % (p, len(a), a.mean() * 100, len(b), b.mean() * 100))
            if not (len(a) >= 10 and len(b) >= 10 and a.mean() - b.mean() >= 0.03):
                ok = False
        x = R[(R.p >= 2) & R[f].notna()]; a, b = x.r[x[f] < 0], x.r[x[f] > 0]
        se = math.sqrt(a.var() / len(a) + b.var() / len(b)) if len(a) > 2 and len(b) > 2 else np.nan; td = (a.mean() - b.mean()) / se if se == se and se > 0 else np.nan
        print('  %s за %s днів: %s; t %.1f → %s' % ('чистий потік', f[1:], ' ; '.join(parts), td, 'ЗАРАХОВАНО' if ok and td >= 2 else 'не зараховано'))


def main():
    F = flows(); B = pd.read_pickle('/tmp/omb_base.pkl'); E = pd.read_pickle('/tmp/oml_ev.pkl')[0.2]; V = {(s, yi, t): v for s, yi, t, v, om in E}
    B = B[B.p >= 2].copy(); ff = [feat(F, r.s, r.t) for r in B.itertuples()]; B['f7'] = [x[0] for x in ff]; B['f30'] = [x[1] for x in ff]
    run('База OML (стоп 50 / без тейка / 14 діб, без пампу > +90%)', B)
    A = B[B.from_lo90 >= 0.865].copy(); j = EX.index((0.3, 1.0, 336)); A['r'] = [V[(r.s, r.yi, r.t)][j] for r in A.itertuples()]
    run('Кандидат A (стоп 30 / тейк 100% / 14 діб)', A)


if __name__ == '__main__':
    main()
