"""MRG (HYPOTHESES.md 13.12.2026): шорт через маржинальну позику замість ф'ючерса. Ставки: /tmp/borrow.json (bot-log: botlog/data/borrow_hist.json).
ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/mrg_run.py"""
import os, sys, json, bisect, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np
import st_lib as S, rob_run as RB, port_run as PR

RULES = {'v2': dict(side=-1, stop=.08, tp=.12, hold=72, usd=1000, slots=8), 'PS': dict(side=-1, stop=.50, tp=.15, hold=336, usd=300, slots=6), 'CR': dict(side=-1, stop=.50, tp=.50, hold=720, usd=300, slots=4)}
FEE_X = 0.001                                             # спот дорожчий за ф'ючерс: +0.05% на кожну сторону


def base(s):
    b = s.replace('USDT', '').replace('USDC', '')
    for p in ('1000000', '1000'):
        if b.startswith(p):
            b = b[len(p):]
    return b


if __name__ == '__main__':
    B = json.load(open('/tmp/borrow.json')); R = {}
    for a, v in B['rates'].items():
        R[a] = ([c[0] for c in v['ch']], [c[1] for c in v['ch']], v['last'])
    def rate(a, day):
        v = R.get(a)
        if v is None or day < v[0][0] or day > v[2]:
            return None
        return v[1][bisect.bisect_right(v[0], day) - 1]
    C = RB.cands(); print('ставки: монет %d із %d опитаних' % (len(R), B['of']))
    for k, cfg in RULES.items():
        Ck = C[C.k == k]; bars = {}; ev = {}
        for s in Ck.s.unique():
            df = S.load_st(s); idx = df.index.values; full = np.arange(idx[0], idx[-1] + 1); d2 = df.reindex(full); bars[s] = (int(idx[0]), d2.o.fillna(0).values, d2.h.fillna(0).values, d2.l.fillna(0).values, d2.c.fillna(0).values, d2.fr.fillna(0).values)
        for s, t in zip(Ck.s.values, Ck.t.values):
            ev.setdefault(int(t), []).append((k, s))
        PR.CFG.clear(); PR.CFG[k] = cfg; T, y, dd = PR.run(ev, bars); usd = cfg['usd']; n = len(T); cost = np.full(n, np.nan); r0 = np.full(n, np.nan); fday = np.zeros(n)
        for i, (s, t, tx) in enumerate(zip(T.s.values, T.t.values, T.tx.values)):
            a = base(s); re = rate(a, int(t) // 24)
            if re is None:
                continue
            c = 0.0; okk = True
            for h in range(int(t), int(tx) + 1):
                rr = rate(a, h // 24)
                if rr is None:
                    rr = re
                c += rr / 24
            cost[i] = c * usd; r0[i] = re; t0, fr = bars[s][0], bars[s][5]; j = int(t) - t0; w = fr[max(j - 24, 0):j]; nz = w[w != 0]
            fday[i] = -nz.sum() if len(nz) else 0.0                                   # скільки шорт платив фандингу за попередню добу (частка; додатне = платив)
        have = np.isfinite(cost); fund = T.fund.values; pnl = T.usd.values
        m1 = np.where(have, pnl - fund - cost - FEE_X * usd, pnl); use2 = have & (r0 < fday); m2 = np.where(use2, pnl - fund - cost - FEE_X * usd, pnl)
        yr = lambda v: [v[(T.t.values >= PR.P[i]) & (T.t.values < PR.P[i + 1])].sum() for i in range(3)]
        print('\n=== %s: угод %d | позика була в списку на день входу: %d угод (%.0f%%) | денна ставка на вході: медіана %.3f%%, 90-й перцентиль %.3f%% | фандинг на ф\'ючерсі: разом $%+.0f (у цих угодах $%+.0f) | позика коштувала б $%.0f' % (k, n, have.sum(), have.mean() * 100, np.nanmedian(r0) * 100, np.nanquantile(r0, .9) * 100, fund.sum(), fund[have].sum(), np.nansum(cost)))
        for lab, v in (('як є (ф\'ючерс)', pnl), ('М1: маржа всюди, де є в списку', m1), ('М2: маржа, лише коли дешевша за фандинг', m2)):
            a = yr(v); print('   %-42s $ %+6.0f / %+6.0f / %+6.0f = %+6.0f (%+.0f%% до «як є»)' % (lab, *a, sum(a), (sum(a) / pnl.sum() - 1) * 100))
        print('   М2 вибирає маржу в %d угодах (%.0f%%); у них: фандинг $%+.0f → позика $%.0f + дорожча комісія $%.0f; економія на угоду $%+.2f' % (use2.sum(), use2.mean() * 100, fund[use2].sum(), cost[use2].sum(), FEE_X * usd * use2.sum(), (m2 - pnl)[use2].mean() if use2.any() else 0))
