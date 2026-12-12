"""AT (HYPOTHESES.md 12.12.2026): 13 ознак зі стрічки угод за розміром заявки для рядків панелі WS2. Дані /tmp/at/{at,atb}/<SYM>.npz.
ST_SUP=cg3 WS2_OUT=/tmp/ws3 python3 research/at_build.py → /tmp/ws3/at.npz"""
import os, sys, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
import numpy as np
import st_lib as S, ws2_search as W

NFN = dict(big_share24='частка обігу в заявках >= $10k за 24 год', big_net24='чистий потік заявок >= $10k за 24 год', big_net168='чистий потік заявок >= $10k за 7 діб', small_net24='чистий потік заявок < $1k за 24 год',
           small_net168='чистий потік заявок < $1k за 7 діб', bs_div24='великі мінус дрібні за 24 год', bs_div168='великі мінус дрібні за 7 діб', whale_net24='чистий потік заявок >= $100k за 24 год',
           whale_net168='чистий потік заявок >= $100k за 7 діб', whale_share24='частка обігу в заявках >= $100k за 24 год', osize_rel='середній розмір заявки: доба до 30 діб', nbig_rel='кількість заявок >= $30k: доба до середньодобової за 30 діб',
           rel_net24='чистий потік відносно великих заявок за 24 год', rel_net168='чистий потік відносно великих заявок за 7 діб')


def load(s):
    P = []
    for d in ('atb', 'at'):
        f = '/tmp/at/%s/%s.npz' % (d, s)
        if os.path.exists(f):
            z = np.load(f); P.append((int(z['h0']), z['A']))
    if not P:
        return None
    h0 = min(p[0] for p in P); h1 = max(p[0] + len(p[1]) for p in P); A = np.zeros((h1 - h0, 32)); 
    for a, M in P:
        A[a - h0:a - h0 + len(M)] += M
    return h0, A


def feats(A):
    cs = np.vstack([np.zeros((1, 32)), np.cumsum(A, 0)]); n = len(A)
    def roll(w):
        i = np.arange(1, n + 1); j = np.maximum(i - w, 0); R = cs[i] - cs[j]; R[:w - 1] = np.nan; return R
    R24, R168, R720 = roll(24), roll(168), roll(720); dv = lambda a, b: np.where(b > 0, a / np.where(b > 0, b, 1), np.nan); F = {}
    def parts(R, lo, hi):
        b = R[:, lo:hi + 1].sum(1); s = R[:, 8 + lo:8 + hi + 1].sum(1); return b, s
    for nm, R in (('24', R24), ('168', R168)):
        tot = R[:, :16].sum(1); b, s = parts(R, 4, 7); F['big_net' + nm] = dv(b - s, tot); b2, s2 = parts(R, 0, 1); F['small_net' + nm] = dv(b2 - s2, tot); F['bs_div' + nm] = F['big_net' + nm] - F['small_net' + nm]
        b3, s3 = parts(R, 6, 7); F['whale_net' + nm] = dv(b3 - s3, tot)
        if nm == '24':
            F['big_share24'] = dv(b + s, tot); F['whale_share24'] = dv(b3 + s3, tot)
        V = R720[:, :8] + R720[:, 8:16]; top = np.cumsum(V[:, ::-1], 1)[:, ::-1]; ok = top <= .2 * V.sum(1, keepdims=True); k = np.where(ok.any(1), ok.argmax(1), 7)       # найменший кошик, від якого «верх» дає <= 20% обігу 30 діб
        NB = np.cumsum((R[:, :8] - R[:, 8:16])[:, ::-1], 1)[:, ::-1]; F['rel_net' + nm] = dv(NB[np.arange(n), k], tot); F['rel_net' + nm][~np.isfinite(R720[:, 0])] = np.nan
    F['osize_rel'] = dv(dv(R24[:, :16].sum(1), R24[:, 16:].sum(1)), dv(R720[:, :16].sum(1), R720[:, 16:].sum(1)))
    nb = lambda R: R[:, 21:24].sum(1) + R[:, 29:32].sum(1); F['nbig_rel'] = dv(nb(R24), nb(R720) / 30)
    return F


if __name__ == '__main__':
    assert S.CG3
    X, OL, OS, ci, t = W.load(); del X, OL, OS; names = S.all_names(); n = len(t); OUT = {k: np.full(n, np.nan, np.float32) for k in NFN}; st = np.flatnonzero(np.r_[True, ci[1:] != ci[:-1]]); en = np.r_[st[1:], n]; miss = 0
    for a, b in zip(st, en):
        L = load(names[int(ci[a])])
        if L is None:
            miss += 1; continue
        h0, A = L; F = feats(A); i = (t[a:b] - h0).astype(np.int64); ok = (i >= 0) & (i < len(A))
        for k, v in F.items():
            OUT[k][a:b][ok] = v[i[ok]]
    np.savez('/tmp/ws3/at.npz', **OUT); print('рядків %d, монет без даних %d; пропуски, %%:' % (n, miss), {k: round(float(np.isnan(v).mean() * 100), 1) for k, v in OUT.items()}); print('медіани:', {k: round(float(np.nanmedian(v)), 4) for k, v in OUT.items()})
