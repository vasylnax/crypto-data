"""EX-2 (HYPOTHESES.md 11.12.2026): виходи CR, PS, LF — навчання / останній рік. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/ex2_run.py"""
import os, sys; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import st_lib as S, ws2_search as W


def main():
    X, O, ci, t, yr, tr, te, tix, base = W.prep(); full = tr | te
    ge = lambda f, th: np.nan_to_num(X[f], nan=-np.inf) >= th; le = lambda f, th: np.nan_to_num(X[f], nan=np.inf) <= th
    R = [('CR шорт «натовп у лонгах»', ge('crowd', 2.873) & ge('loi', 7.1004), -1, (0.5, 0.5, 720)), ('PS шорт «серійний памп, який продають на споті»', ge('dtop24', 0.2069) & le('snet24', -0.04195) & ge('npump90', 3), -1, (0.5, 0.15, 336)),
         ('LF лонг «малий OI + підвищений фандинг»', le('loi', 6.5383) & le('lcap', 8.01) & ge('fsum168', 0.287), 1, (0.5, 1.0, 720))]
    for lab, m, side, cur in R:
        idx = S.dedup_rows(ci, t, np.flatnonzero(full & m), 168); a = yr[idx] < 2; b = yr[idx] == 2; names = S.exit_names(side); days = S.exit_days(side); e0 = S.exit_index(side, *cur)
        v = O[side][idx].astype(float); ma, mb = v[a].mean(0) * 100, v[b].mean(0) * 100
        print('\n%s: %d угод на навчанні, %d на останньому році. Обраний вихід: %s → навчання %+.1f%%, останній рік %+.1f%%' % (lab, a.sum(), b.sum(), names[e0], ma[e0], mb[e0]))
        ST, TP = (S.L_ST, S.L_TP) if side > 0 else (S.S_ST, S.S_TP)
        for hd in S.HOLDS:
            print('  строк %d діб (навчання / останній рік, %% на угоду):' % (hd // 24))
            print('    %-9s' % 'стоп\\тейк' + ''.join('%16s' % ('%d%%' % (x * 100) if x < 1e6 else 'без') for x in TP))
            for st in ST:
                print('    %-9s' % ('%d%%' % (st * 100)) + ''.join('%16s' % ('%+.1f / %+.1f' % (ma[S.exit_index(side, st, tp, hd)], mb[S.exit_index(side, st, tp, hd)])) for tp in TP))
        nb = len(ST) * len(TP) * len(S.HOLDS); print('  трейлінг: ' + ' | '.join('%s: %+.1f / %+.1f' % (names[k], ma[k], mb[k]) for k in range(nb, len(names))))
        better = [k for k in range(len(names)) if ma[k] >= ma[e0] * 4 / 3 and mb[k] >= mb[e0] * 4 / 3 and ma[e0] > 0 and mb[e0] > 0]
        print('  кращі за обраний щонайменше на третину і на навчанні, і на останньому році: ' + ('; '.join('%s (%+.1f / %+.1f; на день строку %+.2f / %+.2f проти %+.2f / %+.2f)' % (names[k], ma[k], mb[k], ma[k] / days[k], mb[k] / days[k], ma[e0] / days[e0], mb[e0] / days[e0]) for k in better) or 'немає'))


if __name__ == '__main__':
    main()
