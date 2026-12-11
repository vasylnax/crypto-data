"""Найближчі разові розблокування токенів для бота (паперове правило UN; research/HYPOTHESES.md: UNL, 10–11.12.2026).
Джерело: відкритий набір DefiLlama emissions (unl_collect.py → /tmp/unl/e). Зіставлення з ф'ючерсом Binance — за ідентифікатором CoinGecko з bt-cg3 (/tmp/cg3_hist.json.gz).
Вихід /tmp/unlf/unl_next.json → гілка bt-unlf: {updated, ev: [{s, day, pct, cat}]} — події від учора до +14 діб, розмір >= 5% від уже розблокованої кількості."""
import ast, glob, gzip, json, os, time

SRC = os.environ.get("UNL_OUT", "/tmp/unl") + "/e"; OUT = "/tmp/unlf"; DAY = 86400


def lit(x):
    if isinstance(x, (dict, list)):
        return x
    for f in (ast.literal_eval, json.loads):
        try:
            return f(x)
        except Exception:  # noqa: BLE001
            pass
    return None


def events(now):
    """Ті самі разові (cliff) події й той самий розмір, що в research/unl_run.py: кількість / уже розблоковано перед подією; події одного дня — разом."""
    out = {}
    for fn in glob.glob(SRC + "/*.json"):
        try:
            d = json.load(open(fn))
        except Exception:  # noqa: BLE001
            continue
        gid = d.get("gecko_id"); meta = lit(d.get("metadata")) or {}
        series = (d.get("documentedData") or {}).get("data") or []
        if not gid or not isinstance(meta, dict) or not series:
            continue
        pts = [sorted((int(p["timestamp"]), float(p.get("unlocked") or 0)) for p in s["data"]) for s in series]
        def cum(t):
            tot = 0.0
            for ps in pts:
                v = 0.0
                for ts, u in ps:
                    if ts >= t:
                        break
                    v = u
                tot += v
            return tot
        for ev in meta.get("events") or []:
            if ev.get("unlockType") != "cliff":
                continue
            t = int(ev.get("timestamp") or 0); n = sum(float(x or 0) for x in (ev.get("noOfTokens") or []))
            if n <= 0 or not (now - DAY <= t <= now + 15 * DAY):
                continue
            base = cum(t - 3600)
            if base <= 0:
                continue
            k = (gid, t // DAY * DAY); e = out.setdefault(k, {"pct": 0.0, "cat": set()}); e["pct"] += n / base; e["cat"].add(str(ev.get("category") or ""))
    return out


def main():
    os.makedirs(OUT, exist_ok=True); now = int(time.time())
    if not os.environ.get("UNL_SKIP"):
        import unl_collect; unl_collect.main()
    J = json.load(gzip.open("/tmp/cg3_hist.json.gz", "rt")); sym = {}
    for s, v in J.items():
        if v.get("id") and not v.get("dead"):
            sym.setdefault(v["id"], s)
    E = events(now); ev = [{"s": sym[g], "day": d, "pct": round(e["pct"], 4), "cat": "+".join(sorted(e["cat"]))} for (g, d), e in sorted(E.items(), key=lambda x: x[0][1]) if g in sym and e["pct"] >= 0.05]
    n_files = len(glob.glob(SRC + "/*.json"))
    print("графіків %d, подій у вікні %d, з ф'ючерсом і >= 5%%: %d" % (n_files, len(E), len(ev)))
    for x in ev:
        print("  ", time.strftime("%Y-%m-%d", time.gmtime(x["day"])), x["s"], "%.1f%%" % (x["pct"] * 100), x["cat"])
    if n_files < 100:
        raise SystemExit("замало графіків — файл не оновлюю")
    json.dump({"updated": now * 1000, "ev": ev}, open(OUT + "/unl_next.json", "w"))


if __name__ == "__main__":
    main()
