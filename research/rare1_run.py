"""RARE-1 (HYPOTHESES.md 12.12.2026): великі позиції в шорті, натовп у лонгах, OI росте на падінні. ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/rare1_run.py"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
import st_lib as S, ws2_search as W

if __name__ == '__main__':
    X, OL, OS, ci, t = W.load(); yl = OL[:, S.exit_index(1, .5, 1.0, 720)].astype(float); ys = OS[:, S.exit_index(-1, .5, .15, 720)].astype(float); ok = np.isfinite(yl) & np.isfinite(ys)
    g = pd.DataFrame({'t': t[ok], 'l': yl[ok], 's': ys[ok]}).groupby('t').transform('mean'); bl = np.full(len(t), np.nan); bs = bl.copy(); bl[ok] = g.l.values; bs[ok] = g.s.values
    tp, cr, o7, r7, loi = X['toppos'], X['crowd'], X['oi168'], X['r168'], X['loi']
    print('toppos: 1%% / 5%% / 50%% рядків = %.2f / %.2f / %.2f | частка рядків з toppos <= 0.65: %.2f%%' % (*np.nanquantile(tp, [.01, .05, .5]), np.nanmean(tp <= .65) * 100))
    A = tp <= .65; B = A & (cr >= 1.9); C = B & (o7 >= .5); Dm = C & (r7 <= -.2)
    for lab, m in (('А: великі позиції в шорті (<= 0.65)', A), ('Б: + натовп у лонгах (>= 1.9)', B), ('В: + OI за тиждень >= +50%', C), ('Г: + ціна за тиждень <= −20% (як SQD)', Dm), ('Б, лише OI <= $3.5 млн', B & (loi <= np.log10(3.5e6))), ('В, лише OI <= $3.5 млн', C & (loi <= np.log10(3.5e6)))):
        out = []
        for pl, pm in (('до 11.2025', t < S.T_L), ('після', t >= S.T_L)):
            idx = S.dedup_rows(ci, t, np.flatnonzero(m & ok & pm), 168)
            if len(idx) < 8:
                out.append('%s: подій %d' % (pl, len(idx))); continue
            l, s, tt = yl[idx], ys[idx], t[idx]
            out.append('%s: подій %d на %d монетах | ЛОНГ %+.1f%% (надлишок %+.1f, t %.1f), стопів %.0f%%, тейків %.0f%% | ШОРТ %+.1f%% (надлишок %+.1f, t %.1f)' % (pl, len(idx), len(set(ci[idx])), l.mean() * 100, (l - bl[idx]).mean() * 100, S.tweek(l - bl[idx], tt), (l < -.45).mean() * 100, (l > .9).mean() * 100, s.mean() * 100, (s - bs[idx]).mean() * 100, S.tweek(s - bs[idx], tt)))
        print(lab + '\n   ' + '\n   '.join(out))
