"""DLX: шорт після оголошення делістингу ф'ючерса Binance на точних часах оголошень (умови — HYPOTHESES.md, запис 26.12.2026 00:21 і доповнення 00:23).
Запуск: python3 -I research/dlx_run.py <тека з ann.json.gz, k5.json.gz, ctl.json.gz>
10 варіантів: A30 A50 B30 B50 (одразу / через годину; стоп 30 / 50%), C30/50 C30/100 C50/50 C50/100 (шорт на відскоку +30 / +50% від мінімуму після оголошення),
C30/100/T50 C50/100/T50 (те саме зі стопом 100% і тейком 50%). Нічого не підбирає."""
import gzip, json, os, sys, time
import numpy as np

D = sys.argv[1]
FEE, SLIP_AB, SLIP_C = 0.002, 0.005, 0.02
T_NEED, MEAN_NEED, N_C_NEED = 2.8, 0.05, 15
WIN_END_GAP = 36 * 3600            # якщо дані тривають до кінця вікна збору — монету не зняли
ky = lambda t: time.strftime("%d.%m.%y %H:%M", time.gmtime(t + 7200))


def hourly(k5):
    """5-хв свічки [t,o,h,l,c,qv] → годинні {година: [o,h,l,c,qv]} (лише години, де є дані)."""
    H = {}
    for t, o, h, l, c, qv in k5:
        k = t // 3600
        x = H.get(k)
        if x is None:
            H[k] = [o, h, l, c, qv]
        else:
            x[1] = max(x[1], h); x[2] = min(x[2], l); x[3] = c; x[4] += qv
    return H


def fund_pnl(F, t_in, t_out, entry, price_at):
    """Фандинг шорта: +ставка × номінал на той момент (частка від суми входу). None, якщо даних фандингу на цей відтинок немає."""
    if not F:
        return None
    ts = [x[0] for x in F]
    if min(ts) > t_in + 9 * 3600 or max(ts) < t_out - 9 * 3600:
        return None
    return sum(r * price_at(t) / entry for t, r in F if t_in < t <= t_out)


def sim(H, hrs, j_in, entry, stop, slip, take=None, same_hour_stop=False):
    """Шорт від години hrs[j_in] за ціною entry. Повертає (результат до фандингу й комісії, індекс години виходу, причина)."""
    lv = entry * (1 + stop); tp = entry * (1 - take) if take else None
    for j in range(j_in, len(hrs)):
        o, h, l, c, _ = H[hrs[j]]
        if h >= lv:                                   # стоп перевіряється першим, також у годину входу (консервативно)
            return -stop - slip * (1 + stop), j, "стоп"
        if tp is not None and l <= tp and j > j_in:   # тейк — лише з наступної години: мінімум години входу міг бути ще до входу
            return take, j, "тейк"
    return 1 - H[hrs[-1]][3] / entry, len(hrs) - 1, "кінець"


def load():
    ann = json.load(gzip.open(os.path.join(D, "ann.json.gz"))); k5 = json.load(gzip.open(os.path.join(D, "k5.json.gz"))); ctl = json.load(gzip.open(os.path.join(D, "ctl.json.gz")))
    return ann, k5, ctl


def events(ann, k5):
    arts = {a["code"]: a for a in ann["arts"]}
    cand = []
    for s, by in k5.items():
        for c, d in by.items():
            if d["k"]:
                cand.append((d["t0"] // 1000, s, c))
    cand.sort()
    ev, last, why = [], {}, {"повтор": 0, "не знято за 21 добу": 0, "торги скінчились до оголошення": 0, "менше 2 год торгів": 0}
    for t0, s, c in cand:
        if s in last and t0 - last[s] < 45 * 86400:
            why["повтор"] += 1; continue
        d = k5[s][c]; K = d["k"]
        vol = [x[0] for x in K if x[5] > 0]                   # архів Binance і після зняття віддає «плоскі» свічки без обсягу — кінець торгів = остання свічка з обсягом
        if not vol:
            why["торги скінчились до оголошення"] += 1; continue
        t_last = vol[-1]; K = [x for x in K if x[0] <= t_last]
        if t_last <= t0:
            why["торги скінчились до оголошення"] += 1; continue
        if t_last >= t0 + 21 * 86400 - WIN_END_GAP:
            why["не знято за 21 добу"] += 1; continue
        H = hourly([x for x in K if x[0] >= (t0 // 3600 + 1) * 3600])
        hrs = sorted(H)
        if len(hrs) < 2:
            why["менше 2 год торгів"] += 1; continue
        last[s] = t0
        pre = [x for x in K if x[0] < t0]
        ev.append({"s": s, "c": c, "t0": t0, "t1": t_last + 300, "H": H, "hrs": hrs, "F": d["f"], "title": arts[c]["title"], "p0": pre[-1][4] if pre else None})
    return ev, why


def run_event(e):
    H, hrs, F = e["H"], e["hrs"], e["F"]
    price_at = lambda t: H[min(hrs, key=lambda k: abs(k * 3600 + 3600 - t))][3]
    out = {}

    def fin(name, j_in, entry, stop, slip, take=None):
        g, j_out, why = sim(H, hrs, j_in, entry, stop, slip, take, same_hour_stop=True)
        t_in = hrs[j_in] * 3600; t_out = hrs[j_out] * 3600 + 3600
        f = fund_pnl(F, t_in, t_out, entry, price_at)
        out[name] = {"g": g - FEE, "f": f, "why": why, "j_in": j_in, "j_out": j_out, "entry": entry, "qv": H[hrs[j_in]][4]}
    for nm, j0 in (("A", 0), ("B", 1)):
        if j0 < len(hrs):
            for st in (0.30, 0.50):
                fin("%s%d" % (nm, st * 100), j0, H[hrs[j0]][0], st, SLIP_AB)
    for X in (0.30, 0.50):
        m = None
        for j in range(len(hrs)):
            o, h, l, c, _ = H[hrs[j]]
            if m is not None and h >= m * (1 + X):
                entry = max(m * (1 + X), o)
                for st in (0.50, 1.00):
                    fin("C%d/%d" % (X * 100, st * 100), j, entry, st, SLIP_C)
                fin("C%d/100/T50" % (X * 100), j, entry, 1.00, SLIP_C, take=0.50)
                break
            m = l if m is None else min(m, l)
    # описове: найбільший відскок від мінімуму після оголошення (по завершених годинах)
    m = None; best = 0.0
    for j in range(len(hrs)):
        o, h, l, c, _ = H[hrs[j]]
        if m is not None:
            best = max(best, h / m - 1)
        m = l if m is None else min(m, l)
    e["bounce"] = best
    return out


def ctl_short(K, F, t_in, t_out, stop):
    """Той самий шорт на контрольній монеті: вхід за відкриттям години t_in, вихід за закриттям останньої години до t_out, той самий стоп."""
    rows = [x for x in K if t_in <= x[0] < t_out]
    if not rows or rows[0][0] != t_in or rows[-1][0] < t_out - 2 * 3600:
        return None
    entry = rows[0][1]
    if entry <= 0:
        return None
    for x in rows:
        if x[2] >= entry * (1 + stop):
            g = -stop - SLIP_AB * (1 + stop); break
    else:
        g = 1 - rows[-1][4] / entry
    f = sum(r for t, r in (F or []) if t_in < t <= t_out)
    return g - FEE + f


def tstat(v):
    v = np.asarray(v, float); n = len(v)
    if n < 3 or v.std(ddof=1) == 0:
        return float("nan")
    return float(v.mean() / (v.std(ddof=1) / np.sqrt(n)))


def main():
    ann, k5, ctl = load()
    ev, why = events(ann, k5)
    print("оголошень із ф'ючерсними назвами:", len(ann["arts"]), "| пар монета-оголошення з даними:", sum(len(v) for v in k5.values()), "| подій після очищення:", len(ev), "| відкинуто:", why)
    if not ev:
        return
    span = (max(e["t0"] for e in ev) - min(e["t0"] for e in ev)) / 86400 / 30.44
    cl = sorted({e["c"] for e in ev}, key=lambda c: min(e["t0"] for e in ev if e["c"] == c))
    print("період:", ky(min(e["t0"] for e in ev)), "→", ky(max(e["t0"] for e in ev)), "| оголошень (кластерів):", len(cl), "| монет на місяць: %.1f" % (len(ev) / span))
    dur = [(e["t1"] - e["t0"]) / 3600 for e in ev]
    print("від оголошення до кінця торгів, год: медіана %.0f, від %.0f до %.0f" % (np.median(dur), min(dur), max(dur)))
    R = [run_event(e) for e in ev]
    drop = [e["H"][e["hrs"][-1]][3] / e["H"][e["hrs"][0]][0] - 1 for e in ev]
    print("ціна від першої години після оголошення до кінця торгів: медіана %+.1f%%, середня %+.1f%%, у мінусі %.0f%%" % (100 * np.median(drop), 100 * np.mean(drop), 100 * np.mean(np.array(drop) < 0)))
    gap = [e["H"][e["hrs"][0]][0] / e["p0"] - 1 for e in ev if e["p0"]]
    print("що вже впало до входу A (ціна перед оголошенням → відкриття першої повної години): медіана %+.1f%%, середня %+.1f%%" % (100 * np.median(gap), 100 * np.mean(gap)))
    b = np.array([e["bounce"] for e in ev])
    print("відскок від мінімуму після оголошення: >= +30%% у %.0f%% монет, >= +50%% у %.0f%%, >= +100%% у %.0f%%" % (100 * (b >= 0.3).mean(), 100 * (b >= 0.5).mean(), 100 * (b >= 1.0).mean()))
    nof = sum(1 for r in R if r.get("A30") and r["A30"]["f"] is None)
    print("подій без даних фандингу (свіжий місяць ще не опубліковано): %d — у головний підсумок не йдуть" % nof)
    t_mid = np.median([e["t0"] for e in ev])
    names = ["A30", "A50", "B30", "B50", "C30/50", "C30/100", "C50/50", "C50/100", "C30/100/T50", "C50/100/T50"]
    print("\n%-12s %5s %5s %8s %8s %7s %6s %8s %8s %9s %8s %7s %s" % ("варіант", "угод", "огол.", "сер.%", "медіана", "плюс%", "t", "1-ша пол", "2-га пол", "без 3 кр.", "найгірша", "стопів%", "підсумок"))
    keep = {}
    for nm in names:
        rows = [(e, r[nm]) for e, r in zip(ev, R) if nm in r and r[nm]["f"] is not None]
        if not rows:
            print("%-12s угод немає" % nm); continue
        p = np.array([x["g"] + x["f"] for _, x in rows]); cc = [e["c"] for e, _ in rows]; tt = np.array([e["t0"] for e, _ in rows])
        cm = {}
        for c, v in zip(cc, p):
            cm.setdefault(c, []).append(v)
        cmean = np.array([np.mean(v) for v in cm.values()]); t = tstat(cmean)
        h1 = p[tt <= t_mid].mean() if (tt <= t_mid).any() else float("nan"); h2 = p[tt > t_mid].mean() if (tt > t_mid).any() else float("nan")
        top3 = sorted(cm, key=lambda c: -sum(cm[c]))[:3]; rest = np.array([v for c, v in zip(cc, p) if c not in top3])
        r3 = rest.mean() if len(rest) else float("nan")
        ok = p.mean() >= MEAN_NEED and h1 > 0 and h2 > 0 and r3 > 0 and t >= T_NEED
        few = nm.startswith("C") and len(p) < N_C_NEED
        verdict = ("замало даних" if few else "ПРОЙШОВ") if ok else "ні"
        stops = np.mean([x["why"] == "стоп" for _, x in rows])
        print("%-12s %5d %5d %+8.1f %+8.1f %7.0f %+6.1f %+8.1f %+8.1f %+9.1f %+8.1f %7.0f %s" % (nm, len(p), len(cm), 100 * p.mean(), 100 * np.median(p), 100 * (p > 0).mean(), t, 100 * h1, 100 * h2, 100 * r3, 100 * p.min(), 100 * stops, verdict))
        keep[nm] = rows
    # фандинг
    for nm in ("A50", "C30/100"):
        if nm in keep:
            f = np.array([x["f"] for _, x in keep[nm]])
            print("фандинг шорта у %s (частка суми угоди): медіана %+.2f%%, середній %+.2f%%, найгірший %+.2f%%, найкращий %+.2f%%" % (nm, 100 * np.median(f), 100 * f.mean(), 100 * f.min(), 100 * f.max()))
    # контроль 1: той самий шорт на випадкових монетах
    for nm, stop, j0 in (("A30", 0.30, 0), ("A50", 0.50, 0), ("B30", 0.30, 1), ("B50", 0.50, 1)):
        if nm not in keep:
            continue
        ex = {}; n_ok = 0; cp = []
        for e, x in keep[nm]:
            t_in = e["hrs"][x["j_in"]] * 3600; t_out = e["hrs"][-1] * 3600 + 3600
            vals = []
            for s2, d2 in sorted((ctl.get(e["c"]) or {}).items()):
                v = ctl_short(d2["k"], d2["f"], t_in, t_out, stop)
                if v is not None:
                    vals.append(v)
                if len(vals) == 5:
                    break
            if len(vals) >= 3:
                n_ok += 1; cp.append(np.mean(vals)); ex.setdefault(e["c"], []).append(x["g"] + x["f"] - np.mean(vals))
        if ex:
            cme = np.array([np.mean(v) for v in ex.values()])
            print("контроль %s: подій із контролем %d; той самий шорт на випадкових монетах %+.1f%%; надлишок події %+.1f%% на угоду, t по оголошеннях %+.1f" % (nm, n_ok, 100 * np.mean(cp), 100 * np.mean([v for vv in ex.values() for v in vv]), tstat(cme)))
    # контроль 2: C проти A на тих самих монетах
    for cn in ("C30/100", "C50/100", "C30/100/T50", "C30/50"):
        if cn not in keep:
            continue
        dif = []; a_same = []; c_same = []
        for e, x in keep[cn]:
            r = R[ev.index(e)]
            if "A50" in r and r["A50"]["f"] is not None:
                a = r["A50"]["g"] + r["A50"]["f"]; c = x["g"] + x["f"]; dif.append(c - a); a_same.append(a); c_same.append(c)
        if dif:
            print("на тих самих %d монетах: %s %+.1f%% проти «одразу» A50 %+.1f%%; різниця %+.1f в.п., t %+.1f" % (len(dif), cn, 100 * np.mean(c_same), 100 * np.mean(a_same), 100 * np.mean(dif), tstat(dif)))
    for X, cn in ((0.3, "C30/100"), (0.5, "C50/100")):
        no = [r["A50"]["g"] + r["A50"]["f"] for e, r in zip(ev, R) if cn not in r and "A50" in r and r["A50"]["f"] is not None]
        if no:
            print("монети БЕЗ відскоку +%d%%: %d; шорт «одразу» A50 на них %+.1f%% на угоду" % (X * 100, len(no), 100 * np.mean(no)))
    for cn in ("C30/100", "C50/100"):
        if cn in keep:
            q = np.array([x["qv"] for _, x in keep[cn]]); hold = [(e["hrs"][x["j_out"]] - e["hrs"][x["j_in"]] + 1) for e, x in keep[cn]]
            print("%s: обсяг ф'ючерса в годину входу: медіана $%.0f тис., десятий відсоток $%.0f тис.; угод на місяць %.1f; тримали, год: медіана %.0f" % (cn, np.median(q) / 1e3, np.percentile(q, 10) / 1e3, len(q) / span, np.median(hold)))
    lastday = [sum(e["H"][k][4] for k in e["hrs"][-24:]) for e in ev]
    print("обсяг за останню добу торгів: медіана $%.1f млн, десятий відсоток $%.2f млн" % (np.median(lastday) / 1e6, np.percentile(lastday, 10) / 1e6))
    print("\nостанні події (для звірки з папером бота):")
    for e, r in list(zip(ev, R))[-8:]:
        def g(nm):
            return "—" if nm not in r else ("%+.0f%%%s" % (100 * (r[nm]["g"] + (r[nm]["f"] or 0)), "" if r[nm]["f"] is not None else "*"))
        print("  %s %-14s T0 %s кінець %s відскок %+.0f%% | A30 %s A50 %s C30/100 %s C30/100/T50 %s C50/100 %s" % (e["c"][:6], e["s"], ky(e["t0"]), ky(e["t1"]), 100 * e["bounce"], g("A30"), g("A50"), g("C30/100"), g("C30/100/T50"), g("C50/100")))
    print("(* — без фандингу: даних за цей місяць ще немає)")


if __name__ == "__main__":
    main()
