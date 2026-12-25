"""CGS14: перший розбір знімків CoinGecko (гілка bt-cgsnap) — умови записано в HYPOTHESES.md ДО розрахунку.
Запуск: python3 -I research/cgs14_run.py <тека зі знімками *.json.gz> [перестановок=1000]
Нічого не підбирає: 11 ознак × 2 строки, рангова кореляція по добах, поріг — перестановками рядів ознак між монетами."""
import gzip, json, os, sys, time
import numpy as np
from scipy.stats import rankdata

D = sys.argv[1]
NP = int(sys.argv[2]) if len(sys.argv) > 2 else 1000
EX = ("binance_futures", "okex_swap", "gate_futures", "hyperliquid", "bybit", "mxc_futures", "bitget_futures", "bingx_futures", "kumex", "huobi_dm")
FEATS = ("A1", "A2", "A3", "B1", "B2", "C1", "C2", "C3", "D1", "D2", "D3")
NAMES = {"A1": "глибина спота / OI", "A2": "перекіс глибини (низ − верх)", "A3": "зміна глибини за добу", "B1": "частка Binance в OI", "B2": "зміна частки Binance за добу",
         "C1": "перекіс покупців пулу", "C2": "зміна резерву пулів за добу", "C3": "резерв пулів / капіталізація", "D1": "зміна частки топ-10 за добу", "D2": "зміна частки топ-1 за добу", "D3": "нових адрес у топ-20"}


def fnum(x):
    try:
        v = float(x)
        return v if np.isfinite(v) else np.nan
    except (TypeError, ValueError):
        return np.nan


def bases(sym):
    b = sym[:-4] if sym.endswith("USDT") else sym
    out = [b]
    for pre in ("1000000", "1000", "1M"):
        if b.startswith(pre) and len(b) > len(pre):
            out += [b[len(pre):], "k" + b[len(pre):]]
            break
    return out


def load():
    snaps = []
    for f in sorted(os.listdir(D)):
        if f.endswith(".json.gz"):
            d = json.load(gzip.open(os.path.join(D, f)))
            snaps.append(d)
    return snaps


def pick_daily(snaps):
    """Один повний знімок на добу, найближчий до 06:30 UTC."""
    by = {}
    for k, d in enumerate(snaps):
        if not d.get("hold"):
            continue
        g = time.gmtime(d["t"]); day = (g.tm_year, g.tm_yday); dist = abs(g.tm_hour * 60 + g.tm_min - 390)
        if day not in by or dist < by[day][0]:
            by[day] = (dist, k)
    return [by[x][1] for x in sorted(by)]


def build(snaps, idx):
    syms = sorted(set().union(*[set(snaps[k]["sup"]) for k in idx]))
    S = {s: i for i, s in enumerate(syms)}; n, T = len(syms), len(idx)
    A = {q: np.full((T, n), np.nan) for q in ("px", "vol", "cap", "up", "dn", "oib", "oit", "buyers", "sellers", "res", "top10", "top1", "new20")}
    prev_top = {}
    for j, k in enumerate(idx):
        d = snaps[k]; dv = d.get("deriv") or {}
        for s, v in d["sup"].items():
            i = S[s]; A["px"][j, i] = fnum(v[0]); A["cap"][j, i] = fnum(v[1]); A["vol"][j, i] = fnum(v[5])
            ob = 0.0; ot = 0.0
            for e in EX:
                x = dv.get(e) or {}
                for b in (bases(s) if e != "binance_futures" else bases(s)[:1]):
                    if b in x:
                        o = fnum(x[b][0]); o = 0.0 if not np.isfinite(o) else o
                        ot += o
                        if e == "binance_futures":
                            ob += o
                        break
            A["oib"][j, i] = ob; A["oit"][j, i] = ot
        for s, v in (d.get("depth") or {}).items():
            if s in S:
                A["up"][j, S[s]] = fnum(v.get("up")); A["dn"][j, S[s]] = fnum(v.get("dn"))
        for s, v in (d.get("pool") or {}).items():
            if s in S and len(v) >= 8:
                A["buyers"][j, S[s]] = fnum(v[5]); A["sellers"][j, S[s]] = fnum(v[6]); A["res"][j, S[s]] = fnum(v[7])
        cur = {}
        for s, h in (d.get("hold") or {}).items():
            if s not in S or not h:
                continue
            pc = [fnum(x[2]) for x in h]; pc = sorted((0.0 if not np.isfinite(p) else p for p in pc), reverse=True)
            A["top10"][j, S[s]] = sum(pc[:10]); A["top1"][j, S[s]] = pc[0]
            t20 = set(x[0] for x in h[:20])
            if s in prev_top and len(h) >= 20 and prev_top[s][1] >= 20:
                A["new20"][j, S[s]] = len(t20 - prev_top[s][0])
            cur[s] = (t20, len(h))
        prev_top = cur
    return syms, A


def features(A):
    with np.errstate(divide="ignore", invalid="ignore"):
        dep = A["up"] + A["dn"]
        F = {}
        F["A1"] = np.where(A["oit"] > 0, dep / A["oit"], np.nan)
        F["A2"] = np.where(dep > 0, (A["dn"] - A["up"]) / dep, np.nan)
        F["A3"] = np.full_like(dep, np.nan); F["A3"][1:] = np.log(dep[1:] / dep[:-1])
        sh = np.where(A["oit"] > 0, A["oib"] / A["oit"], np.nan)
        F["B1"] = sh
        F["B2"] = np.full_like(dep, np.nan); F["B2"][1:] = sh[1:] - sh[:-1]
        bs = A["buyers"] + A["sellers"]
        F["C1"] = np.where(bs > 0, (A["buyers"] - A["sellers"]) / bs, np.nan)
        F["C2"] = np.full_like(dep, np.nan); F["C2"][1:] = np.log(A["res"][1:] / A["res"][:-1])
        F["C3"] = np.where(A["cap"] > 0, A["res"] / A["cap"], np.nan)
        F["D1"] = np.full_like(dep, np.nan); F["D1"][1:] = A["top10"][1:] - A["top10"][:-1]
        F["D2"] = np.full_like(dep, np.nan); F["D2"][1:] = A["top1"][1:] - A["top1"][:-1]
        F["D3"] = A["new20"]
        for k in F:
            F[k] = np.where(np.isfinite(F[k]), F[k], np.nan)
    return F


def stats(f, r, uni, rng=None, want_q=True):
    """f, r, uni: (T, n). Повертає (t, середня кореляція, діб, знаки половин, різниця п'ятих частин у в.п., t різниці, середня кількість монет)."""
    ics, qs, ns = [], [], []
    for j in range(f.shape[0]):
        m = uni[j] & np.isfinite(f[j]) & np.isfinite(r[j])
        k = int(m.sum())
        if k < 50:
            continue
        x = f[j, m]; y = r[j, m]
        if np.all(x == x[0]):
            continue
        rx = rankdata(x); ry = rankdata(y)
        ics.append(np.corrcoef(rx, ry)[0, 1]); ns.append(k)
        if want_q:
            ex = np.clip(y - np.median(y), -0.5, 0.5)
            o = np.lexsort((rng.random(k), x)); q = max(1, k // 5)
            qs.append(ex[o[-q:]].mean() - ex[o[:q]].mean())
    n = len(ics)
    if n < 4:
        return (np.nan, np.nan, n, (0, 0), np.nan, np.nan, 0)
    ic = np.array(ics); sd = ic.std(ddof=1); t = ic.mean() / (sd / np.sqrt(n)) if sd > 0 else np.nan
    h = n // 2; sg = (int(np.sign(ic[:h].mean())), int(np.sign(ic[h:].mean())))
    if want_q:
        qa = np.array(qs); qsd = qa.std(ddof=1); qt = qa.mean() / (qsd / np.sqrt(n)) if qsd > 0 else np.nan
        return (t, ic.mean(), n, sg, 100 * qa.mean(), qt, float(np.mean(ns)))
    return (t, ic.mean(), n, sg, np.nan, np.nan, float(np.mean(ns)))


def main():
    snaps = load(); idx = pick_daily(snaps)
    syms, A = build(snaps, idx); T, n = A["px"].shape
    days = [time.strftime("%d.%m %H:%M", time.gmtime(snaps[k]["t"])) for k in idx]
    print("знімків", len(snaps), "| добових моментів", T, "|", days[0], "→", days[-1], "| монет", n)
    gaps = [(snaps[idx[j + 1]]["t"] - snaps[idx[j]]["t"]) / 3600 for j in range(T - 1)]
    print("проміжки між добовими моментами, год: мін %.1f, медіана %.1f, макс %.1f" % (min(gaps), float(np.median(gaps)), max(gaps)))
    with np.errstate(invalid="ignore"):
        uni = (A["px"] > 0) & (A["vol"] >= 1e5) & (A["oib"] > 0)
    print("монет у відборі на добу: мін %d, медіана %d, макс %d" % (uni.sum(1).min(), int(np.median(uni.sum(1))), uni.sum(1).max()))
    R = {}
    for h, nm in ((1, "24"), (3, "72")):
        r = np.full((T, n), np.nan)
        with np.errstate(divide="ignore", invalid="ignore"):
            r[:-h] = A["px"][h:] / A["px"][:-h] - 1
        R[nm] = np.where(np.isfinite(r), r, np.nan)
        md = [float(np.nanmedian(R[nm][j][uni[j]])) for j in range(T - h)]
        print("строк %s год: діб із результатом %d, медіана ринку по добах: середня %+.2f%%, від %+.2f%% до %+.2f%%" % (nm, T - h, 100 * np.mean(md), 100 * min(md), 100 * max(md)))
    F = features(A)
    for k in FEATS:
        c = [int((uni[j] & np.isfinite(F[k][j])).sum()) for j in range(T)]
        print("  покриття %-3s %-34s діб з ≥50 монет: %2d, монет на добу (медіана серед таких діб): %d" % (k, NAMES[k], sum(x >= 50 for x in c), int(np.median([x for x in c if x >= 50] or [0]))))
    rng = np.random.default_rng(20261225)
    res = {}
    for k in FEATS:
        for nm in ("24", "72"):
            res[(k, nm)] = stats(F[k], R[nm], uni, rng)
    # перестановки: монета i отримує всю історію ознак монети j (одна перестановка для всіх ознак)
    mx = np.zeros(NP); cnt = {q: 0 for q in res}
    prng = np.random.default_rng(7)
    t0 = time.time()
    for p in range(NP):
        pi = prng.permutation(n); best = 0.0
        for k in FEATS:
            fp = F[k][:, pi]
            for nm in ("24", "72"):
                t = stats(fp, R[nm], uni, want_q=False)[0]
                if np.isfinite(t):
                    best = max(best, abs(t))
                    if np.isfinite(res[(k, nm)][0]) and abs(t) >= abs(res[(k, nm)][0]):
                        cnt[(k, nm)] += 1
        mx[p] = best
    thr = float(np.percentile(mx, 95))
    print("перестановок %d за %.0f с | поріг (95%% найбільших |t| із 22): %.2f | медіана найбільшого |t|: %.2f" % (NP, time.time() - t0, thr, float(np.median(mx))))
    print("%-3s %-34s %-4s %5s %7s %7s %5s %7s %9s %7s %6s %s" % ("", "ознака", "год", "діб", "монет", "кор.", "t", "p(1)", "5-ті в.п.", "t(5-х)", "знаки", "підсумок"))
    for k in FEATS:
        for nm in ("24", "72"):
            t, ic, nd, sg, q, qt, nc = res[(k, nm)]
            need = 1.0 if nm == "24" else 2.0
            ok1 = np.isfinite(t) and abs(t) > thr; ok2 = sg[0] == sg[1] and sg[0] != 0; ok3 = np.isfinite(q) and abs(q) >= need
            verdict = "КАНДИДАТ" if (ok1 and ok2 and ok3) else "ні (%s)" % ", ".join(x for x, o in (("t нижче порога", ok1), ("знак міняється", ok2), ("різниця мала", ok3)) if not o)
            print("%-3s %-34s %-4s %5d %7.0f %+7.3f %+5.1f %7.3f %+9.2f %+7.1f %6s %s" % (k, NAMES[k], nm, nd, nc, ic, t, cnt[(k, nm)] / NP, q, qt, "%+d/%+d" % sg, verdict))
    tt = [abs(v[0]) for v in res.values() if np.isfinite(v[0])]
    print("найбільше |t| серед 22: %.2f; частка перестановок із не меншим найбільшим |t|: %.3f" % (max(tt), float((mx >= max(tt)).mean())))


if __name__ == "__main__":
    main()
