"""PORT (HYPOTHESES.md 13.12.2026): керування набором — заміна прибуткових шортів, закриття шортів проти лонгів, усереднення лонгів. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/port_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, rob_run as RB

CFG = {'v2': dict(side=-1, stop=.08, tp=.12, hold=72, usd=1000, slots=8), 'L1': dict(side=1, stop=.34, tp=1.0, hold=720, usd=750, slots=8), 'LF': dict(side=1, stop=.50, tp=1.0, hold=720, usd=150, slots=12)}
D = lambda y, m: int(pd.Timestamp(y, m, 1).timestamp() // 3600); P = [D(2023, 11), D(2024, 11), D(2025, 11), D(2027, 1)]


def run(ev, bars, rot=None, rot_always=False, vs=None, avg=False):
    """ev: {година: [(правило, монета)]}; bars: монета → (перша година, o, h, l, c)."""
    op = []; done = []; hours = sorted(ev); H0, H1 = hours[0], hours[-1] + 721
    def px(s, H, col):
        t0, a = bars[s][0], bars[s][col]; i = H - t0
        return a[i] if 0 <= i < len(a) and (col == 5 or a[i] > 0) else None
    def close(p, price, H, why):
        c = CFG[p['k']]; r = c['side'] * (price / p['e'] - 1); usd = p['usd'] * r - S.COST * p['usd'] - (S.SLIP * p['usd'] if why == 'стоп' else 0) - c['side'] * p['f'] * p['usd']
        if p.get('add'):
            usd += p['add'] * c['side'] * (price / p['ae'] - 1) - S.COST * p['add'] - (S.SLIP * p['add'] if why == 'стоп' else 0)
        done.append((p['k'], p['t'], H, usd, why, p['s'], -c['side'] * p['f'] * p['usd'])); op.remove(p)
    for H in range(H0, H1):
        for k, s in ev.get(H, ()):                                          # входи за відкриттям години
            if any(q['s'] == s for q in op):
                continue
            o = px(s, H, 1)
            if o is None:
                continue
            c = CFG[k]; same = [q for q in op if q['k'] == k]
            if k == 'v2' and rot is not None and (rot_always or len(same) >= c['slots']):
                best = None
                for q in same:
                    qo = px(q['s'], H, 1)
                    if qo is not None and q['t'] < H:
                        g = -(qo / q['e'] - 1)
                        if g >= rot and (best is None or g > best[0]):
                            best = (g, q, qo)
                if best:
                    close(best[1], best[2], H, 'заміна'); same = [q for q in op if q['k'] == k]
            if len(same) >= c['slots']:
                continue
            e = o; first = H
            if k == 'v2':                                                   # як у боті: лімітка на 2% вище закриття години сигналу, виконана цієї години H
                e = None; hH = px(s, H, 2)
                for i in range(H - 6, H):
                    ci_ = px(s, i, 4)
                    if ci_ is None or hH is None or hH < ci_ * 1.02:
                        continue
                    if all((px(s, j, 2) or 0) < ci_ * 1.02 for j in range(i + 1, H)):
                        e = ci_ * 1.02; break
                if e is None:
                    e = o
                first = H + 1                                               # стоп і тейк — з наступної години
            op.append(dict(k=k, s=s, t=H, e=e, usd=c['usd'], first=first, f=0.0))
        for p in list(op):                                                  # свічка години
            c = CFG[p['k']]; h, l, cl = px(p['s'], H, 2), px(p['s'], H, 3), px(p['s'], H, 4)
            if H < p['first']:
                p['c'] = cl if cl else p['e']; continue
            fr = px(p['s'], H, 5); p['f'] += (fr or 0.0) if fr == fr else 0.0
            if h is None:
                if H - p['t'] >= c['hold']:
                    close(p, p['e'], H, 'час')
                continue
            sp = p['e'] * (1 - c['side'] * c['stop']); tp = p['e'] * (1 + c['side'] * c['tp'])
            if (c['side'] > 0 and l <= sp) or (c['side'] < 0 and h >= sp):
                close(p, sp, H, 'стоп'); continue
            if (c['side'] > 0 and h >= tp) or (c['side'] < 0 and l <= tp):
                close(p, tp, H, 'тейк'); continue
            if avg and c['side'] > 0 and not p.get('add'):
                lv = p['e'] * (1 - (.25 if p['k'] == 'LF' else .17))
                if l <= lv:
                    p['add'] = p['usd'] * .5; p['ae'] = lv
            if H - p['t'] + 1 >= c['hold']:
                close(p, cl, H, 'час'); continue
            p['c'] = cl
        if vs is not None:                                                  # шорти проти лонгів, за закриттям години
            lu = sum(q['usd'] * (q.get('c', q['e']) / q['e'] - 1) for q in op if CFG[q['k']]['side'] > 0)
            if lu <= -300:
                for q in [q for q in op if q['k'] == 'v2' and q['t'] < H and -(q.get('c', q['e']) / q['e'] - 1) >= vs]:
                    close(q, q['c'], H, 'проти лонгів')
    T = pd.DataFrame(done, columns=['k', 't', 'tx', 'usd', 'why', 's', 'fund']).sort_values('tx'); eq = np.cumsum(T.usd.values); dd = (np.maximum.accumulate(np.r_[0, eq]) - np.r_[0, eq]).max()
    return T, [T[(T.t >= P[i]) & (T.t < P[i + 1])].usd.sum() for i in range(3)], dd


if __name__ == '__main__':
    C = RB.cands(); C = C[C.k.isin(CFG)]; bars = {}; ev = {}
    for s in C.s.unique():
        df = S.load_st(s); idx = df.index.values; full = np.arange(idx[0], idx[-1] + 1); d2 = df.reindex(full); bars[s] = (int(idx[0]), d2.o.fillna(0).values, d2.h.fillna(0).values, d2.l.fillna(0).values, d2.c.fillna(0).values, d2.fr.fillna(0).values if 'fr' in d2 else np.zeros(len(d2)))
    for k, s, t in zip(C.k.values, C.s.values, C.t.values):
        ev.setdefault(int(t), []).append((k, s))
    for H in ev:
        ev[H].sort(key=lambda x: {'L1': 0, 'v2': 1, 'LF': 2}[x[0]])
    def show(lab, **kw):
        T, y, dd = run(ev, bars, **kw); by = T.groupby('k').usd.agg(['size', 'sum']); w = T.why.value_counts()
        print('%-44s $ %+6.0f / %+6.0f / %+6.0f = %+6.0f | просадка $%4.0f | v2 %d угод $%+.0f, L1 %d $%+.0f, LF %d $%+.0f | %s' % (lab, *y, sum(y), dd, by.loc['v2', 'size'], by.loc['v2', 'sum'], by.loc['L1', 'size'], by.loc['L1', 'sum'], by.loc['LF', 'size'], by.loc['LF', 'sum'], ', '.join('%s %d' % (a, b) for a, b in w.items() if a not in ('стоп', 'тейк', 'час'))), flush=True)
    show('P0: як є')
    for X in (.04, .06, .08):
        show('P1: заміна при зайнятих місцях, плюс >= %d%%' % (X * 100), rot=X)
    for X in (.04, .06, .08):
        show('P2: заміна при кожному сигналі, плюс >= %d%%' % (X * 100), rot=X, rot_always=True)
    for X in (.04, .06, .08):
        show('P3: шорти >= %d%% закрити, коли лонги <= −$300' % (X * 100), vs=X)
    show('P4: усереднення лонгів один раз', avg=True)
    show('P5: P1 (6%) + усереднення', rot=.06, avg=True)
