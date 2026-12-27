"""EXC (HYPOTHESES.md 27.12.2026): вихід за умовами входу — раз на добу, якщо угода в плюсі, а умови правила вже не виконуються, закрити.
ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/exc_run.py     (потрібні /tmp/bth_*, панель ws2 і /tmp/ws3/rob_c.pkl)"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, rob_run as RB, ws2_search as W, l1a_run as A, dx_run as DX, ent_run as E

MIX = E.MIX
SIDE = dict(L1=1, LF=1, PS=-1)
VARS = [('L1', 'all', 0.0, '1) L1: усі умови, поріг 0'), ('L1', 'all', 0.10, '2) L1: усі умови, поріг +10%'), ('L1', 'core', 0.0, '3) L1: лише OI/кап >= 0.40, поріг 0'),
        ('PS', 'all', 0.0, '4) PS: усі умови, поріг 0'), ('PS', 'all', 0.10, '5) PS: усі умови, поріг +10%'), ('LF', 'all', 0.0, '6) LF: усі умови, поріг 0'), ('LF', 'all', 0.10, '7) LF: усі умови, поріг +10%')]


def cond_sets():
    """{(правило, вид): {ci: множина годин, коли умови виконуються}}."""
    out = {}
    H = A.load()
    for kind, G in (('all', H[A.mask(H, om=0.4)]), ('core', H[np.nan_to_num(H.om.values) >= 0.4])):
        out[('L1', kind)] = {int(c): set(g.t.values.astype(np.int64).tolist()) for c, g in G.groupby('ci')}
    X, O, ci, t, yr, tr, te, tix, base = W.prep()
    ge = lambda f, th: np.nan_to_num(X[f], nan=-np.inf) >= th; le = lambda f, th: np.nan_to_num(X[f], nan=np.inf) <= th
    for k, m in (('PS', ge('dtop24', 0.2069) & le('snet24', -0.04195) & ge('npump90', 3)), ('LF', le('loi', 6.5383) & le('lcap', 8.01) & ge('fsum168', 0.287))):
        d = {}
        for c_, t_ in zip(ci[m].astype(int), t[m].astype(np.int64)):
            d.setdefault(int(c_), set()).add(int(t_))
        out[(k, 'all')] = d
    return out


def alt(C, CS, k, kind, thr):
    """Кандидати правила k з виходом EXC: нові (r, tx) і позначка, хто закритий достроково."""
    names = {s: i for i, s in enumerate(S.all_names())}; side = SIDE[k]; cs = CS[(k, kind)]
    m = (C.k == k).values; r2 = C.r.values.copy(); tx2 = C.tx.values.copy(); early = np.zeros(len(C), bool)
    for s, g in C[m].groupby('s'):
        ci = names[s]; t0, (h, l, c), P = DX.paths(ci); ok = cs.get(ci, set()); N = len(c)
        for i_row, t, tx in zip(g.index, g.t.values, g.tx.values):
            i = int(t) - t0; jx = int(tx) - t0; e = c[i]; P0 = P[i + 1] if i + 1 < N else P[i]
            j = i + 24
            while j < jx and j < N:
                cj = c[j]
                if cj > 0:
                    pnl = side * (cj / e - 1) - S.COST - side * (P[j] - P0)
                    if pnl > thr and (int(t) + (j - i)) not in ok:
                        r2[i_row] = pnl; tx2[i_row] = j + t0; early[i_row] = True; break
                j += 24
    C2 = C.copy(); C2['r'] = r2; C2['tx'] = tx2; C2['early'] = early
    return C2


def line(lab, m, base=None):
    better = '' if base is None else (' → КРАЩИЙ за P0' if (m[1] > base[1] and m[2] > base[2] and m[0] / m[7] >= base[0] / base[7] and m[6] >= base[6] * 1.2) else ' → не кращий за P0')
    print('%s\n      разом %+.0f$ (навчання %+.0f, останній рік %+.0f) | $/міс %+.0f / %+.0f / %+.0f | найгірший місяць %+.0f | просадка $%.0f | $/просадка %.1f | пік застави $%.0f | угод %d (L1 %d, LF %d, PS %d) | внесок L1 %+.0f, LF %+.0f, PS %+.0f%s' % (
        lab, m[0], m[1], m[2], m[3], m[4], m[5], m[6], m[7], m[0] / m[7], m[8], m[11], m[15], m[16], m[17], m[12], m[13], m[14], better))


def main():
    assert S.CG3
    C = E.prep(); C['m'] = 1.0; C = C[['k', 's', 't', 'tx', 'r', 'm']].copy(); CS = cond_sets()
    print('КРОК 1 — на угоду, без місць (перерва 168 год)')
    ALT = {}
    for k, kind, thr, lab in VARS:
        C2 = alt(C, CS, k, kind, thr); ALT[lab] = C2
        old = RB.CFG[k]['slots']; RB.CFG[k]['slots'] = 10 ** 6
        T0, _ = RB.run(C, [k], (), 0); T2, _ = RB.run(C2, [k], (), 0); RB.CFG[k]['slots'] = old
        # ті самі входи (перші T0): порівняння результату на тих самих угодах
        M2 = C2[C2.k == k].drop_duplicates(['s', 't']).set_index(['s', 't']); x = M2.reindex(pd.MultiIndex.from_arrays([T0.s, T0.t]))
        e = x.early.values.astype(bool); tp = MIX and dict(L1=1.0, LF=1.0, PS=0.15)[k]
        was_tp = (T0.r.values[e] > tp - 0.05).mean() if e.any() else np.nan; was_loss = (T0.r.values[e] < 0).mean() if e.any() else np.nan
        hold0 = (T0.tx - T0.t).mean() / 24; hold2 = (x.tx.values - T0.t.values).mean() / 24
        print('  %-40s угод %4d | достроково закрито %3.0f%% | на угоду: було %+6.2f%% → стало %+6.2f%% | серед достроково закритих у базі дійшли б до тейка %3.0f%%, закінчились би мінусом %3.0f%% (їхній результат: був %+6.2f%% → став %+6.2f%%) | тримали %.1f → %.1f діб' % (
            lab, len(T0), 100 * e.mean(), 100 * T0.r.mean(), 100 * x.r.values.mean(), 100 * was_tp, 100 * was_loss, 100 * T0.r.values[e].mean() if e.any() else np.nan, 100 * x.r.values[e].mean() if e.any() else np.nan, hold0, hold2))
    print('\nКРОК 2 — долари з місцями (рахунок $12.9 тис.; медіана 5 прогонів)')
    base = E.ev(C, MIX); line('P0 чинний набір', base)
    best = {}
    for k, kind, thr, lab in VARS:
        C2 = ALT[lab][['k', 's', 't', 'tx', 'r', 'm']]; m = E.ev(C2, MIX); line('P0, але ' + lab, m, base)
        if k not in best or m[0] > best[k][0]:
            best[k] = (m[0], lab)
    Call = C.copy()
    for k, (_, lab) in best.items():
        a = ALT[lab]; mk = (Call.k == k).values; Call.loc[mk, 'r'] = a.r.values[mk]; Call.loc[mk, 'tx'] = a.tx.values[mk]
    line('УСІ три правила з EXC (найкращий варіант кожного: %s)' % '; '.join(v[1][:2] for v in best.values()), E.ev(Call, MIX), base)


if __name__ == '__main__':
    main()
