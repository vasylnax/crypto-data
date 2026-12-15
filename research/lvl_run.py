"""LVL-1 (HYPOTHESES.md 15.12.2026): чи тримає ціну «рівень викупу» з години пампу. Дані: /tmp/tick/min5/<SYM>.npz. ST_SUP=cg3 python3 research/lvl_run.py"""
import json, os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S

D = '/tmp/tick/min5'; SPLIT = int(pd.Timestamp('2026-06-01').timestamp() // 3600); LAB = {'A': 'A рівень старту', 'B': 'B найтовстіший рівень', 'C': 'C середня ціна покупок'}


def levels(z, t):
    m = z['m']; a = np.searchsorted(m, t * 60); b = np.searchsorted(m, t * 60 + 60)
    if b - a < 20:
        return None
    o = z['o'][a:b]; h = z['h'][a:b]; buy = z['buy'][a:b].astype(float); bv = z['bvw'][a:b]; ok = np.isfinite(bv) & (buy > 0)
    if ok.sum() < 10:
        return None
    op = o[0]; hi = h.max(); i = np.flatnonzero(h >= op * 1.02)
    if not len(i) or hi <= op * 1.05:
        return None
    w = slice(i[0], i[0] + 10); A = np.nansum(bv[w] * buy[w] * ok[w]) / max(np.nansum(buy[w] * ok[w]), 1e-9)
    bins = np.floor(np.log(bv[ok] / op) / .005).astype(int); prof = pd.Series(buy[ok]).groupby(bins).sum(); B = op * np.exp((prof.idxmax() + .5) * .005)
    C = np.nansum(bv[ok] * buy[ok]) / buy[ok].sum()
    return op, hi, {'A': A, 'B': B, 'C': C}


def after(df, t, L):
    """Після години пампу: дотик до рівня за 72 год / 7 діб; що раніше після дотику; угода з лімітки."""
    i0 = df.index.searchsorted(t) + 1; lo = df.l.values[i0:i0 + 168 + 73]; hi = df.h.values[i0:i0 + 168 + 73]; cl = df.c.values[i0:i0 + 168 + 73]
    if len(lo) < 168:
        return None
    tch = np.flatnonzero(lo[1:168] <= L) + 1                      # не раніше ніж через годину після пампу
    t72 = bool(len(tch) and tch[0] < 72)
    if not len(tch):
        return t72, False, np.nan, np.nan, np.nan
    j = tch[0]; l2 = lo[j:j + 72]; h2 = hi[j:j + 72]; c2 = cl[j:j + 72]
    def first(x):
        u = np.flatnonzero(h2[1:] >= L * (1 + x)); d = np.flatnonzero(l2 <= L * (1 - x)); uu = u[0] + 1 if len(u) else 10**9; dd = d[0] if len(d) else 10**9
        return 0 if uu == dd == 10**9 else (1 if uu < dd else -1)
    r = None
    for k in range(len(l2)):
        if l2[k] <= L * .95:
            r = -.05 - .003; break
        if (k > 0 and h2[k] >= L * 1.10) or (k == 0 and c2[k] >= L * 1.10):
            r = .10; break
    if r is None:
        r = c2[-1] / L - 1
    return t72, True, first(.05), first(.10), r - .001


if __name__ == '__main__':
    P = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tick5_plan.json')))['ev']; rng = np.random.default_rng(15122026); E = []; cache = {}
    for sym, t, r in P:
        p = os.path.join(D, sym + '.npz')
        if not os.path.exists(p):
            continue
        if sym not in cache:
            cache = {sym: (np.load(p), S.load_st(sym))}
        z, df = cache[sym]; lv = levels(z, t)
        if lv:
            E.append((sym, t, df, *lv))
    print('подій із рівнями', len(E), 'із', len(P))
    dep = {k: np.array([(hi - L[k]) / (hi - op) for _, _, _, op, hi, L in E]) for k in 'ABC'}
    for k in 'ABC':
        print('%s: глибина рівня від максимуму до відкриття — медіана %.0f%%, чверті %.0f%% / %.0f%%; над відкриттям години в середньому %+.1f%%' % (LAB[k], np.median(dep[k]) * 100, np.quantile(dep[k], .25) * 100, np.quantile(dep[k], .75) * 100, np.mean([L[k] / op - 1 for _, _, _, op, hi, L in E]) * 100))
    rows = []
    for n, (sym, t, df, op, hi, L) in enumerate(E):
        for k in 'ABC':
            f = dep[k][rng.integers(len(E))]; ctl = hi - f * (hi - op)
            for name, lev in ((k, L[k]), (k + ' контроль', ctl)):
                x = after(df, t, lev)
                if x:
                    rows.append((name, t, *x))
        x = after(df, t, op)
        if x:
            rows.append(('D відкриття години', t, *x))
    A = pd.DataFrame(rows, columns=['k', 't', 't72', 't168', 'f5', 'f10', 'r'])
    for name in ('A', 'A контроль', 'B', 'B контроль', 'C', 'C контроль', 'D відкриття години'):
        g = A[A.k == name]; tr = g[g.t168]; out = []
        for lab, q in (('до 31.05', tr[tr.t < SPLIT]), ('з 01.06', tr[tr.t >= SPLIT])):
            w = q.groupby(q.t // 168).r.mean(); tt = w.mean() / w.std() * np.sqrt(len(w)) if len(w) > 2 else 0; out.append('%s: %d угод %+.2f%% (t %+.1f)' % (lab, len(q), q.r.mean() * 100, tt))
        print('%-20s подій %d | повернення до рівня: 72 год %.0f%%, 7 діб %.0f%% | після дотику спершу +5%%: %.0f%%, спершу −5%%: %.0f%% | ±10%%: %.0f%% / %.0f%% | угода: %s | тейків %.0f%%, стопів %.0f%%' % (
            name, len(g), g.t72.mean() * 100, g.t168.mean() * 100, (tr.f5 > 0).mean() * 100, (tr.f5 < 0).mean() * 100, (tr.f10 > 0).mean() * 100, (tr.f10 < 0).mean() * 100, ' | '.join(out), (tr.r > .09).mean() * 100, (tr.r < -.05).mean() * 100))
