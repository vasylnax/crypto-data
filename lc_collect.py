"""LunarCrush API v4: історія соціальної активності монет (X, Reddit, YouTube, TikTok) з 2020 року. Ключ лише зі змінної оточення LUNARCRUSH_KEY (секрет GitHub).
Режими: probe — перевірка ключа і формату (кілька запитів); run — денні ряди для монет Binance-ф'ючерсів. Вихід: /tmp/lc (гілка bt-lc)."""
import gzip, json, os, sys, time, urllib.error, urllib.parse, urllib.request

OUT = "/tmp/lc"; os.makedirs(OUT, exist_ok=True)
KEY = os.environ.get("LUNARCRUSH_KEY", ""); BASE = "https://lunarcrush.com/api4/public"
BUDGET = int(os.environ.get("LC_BUDGET", "1800")); LOG = {"req": 0, "429": 0, "fail": 0, "last_err": ""}; PACE = float(os.environ.get("LC_PACE", "6.5"))   # план Light: 10 запитів на хвилину, 2,000 на добу
T0 = 1696118400


def get(path, **q):
    if LOG["req"] >= BUDGET:
        raise RuntimeError("budget")
    url = BASE + path + ("?" + urllib.parse.urlencode(q) if q else "")
    for k in range(4):
        time.sleep(PACE); LOG["req"] += 1
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"Authorization": "Bearer " + KEY, "Accept": "application/json", "User-Agent": "crypto-data research"}), timeout=60) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            LOG["last_err"] = "HTTP %d %s" % (e.code, e.read()[:200].decode("utf-8", "replace"))
            if e.code == 429:
                LOG["429"] += 1; time.sleep(60); continue
            if e.code in (400, 401, 402, 403, 404):
                return None
            time.sleep(10)
        except Exception as e:  # noqa: BLE001
            LOG["last_err"] = type(e).__name__; time.sleep(10)
    LOG["fail"] += 1
    return None


def shape(x, depth=0):
    if isinstance(x, dict):
        return {k: shape(v, depth + 1) for k, v in list(x.items())[:40]} if depth < 3 else "{%d}" % len(x)
    if isinstance(x, list):
        return ["n=%d" % len(x)] + ([shape(x[0], depth + 1), shape(x[-1], depth + 1)] if x and depth < 3 else [])
    return x if not isinstance(x, str) else x[:60]


def save(name, obj):
    with gzip.open("%s/%s.json.gz" % (OUT, name), "wt") as f:
        json.dump(obj, f, separators=(",", ":"))
    json.dump(dict(LOG, finished=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())), open(OUT + "/_log.json", "w"))


def probe():
    res = {}; now = int(time.time())

    def t(name, path, **q):
        d = get(path, **q); res[name] = shape(d) if d is not None else "ERR " + LOG["last_err"]; print(name, json.dumps(res[name], ensure_ascii=False)[:1400], flush=True); return d
    t("coins_list", "/coins/list/v2", limit=5)
    t("ts_day_all", "/coins/iotx/time-series/v2", bucket="day", interval="all")
    t("ts_day_range", "/coins/iotx/time-series/v2", bucket="day", start=T0, end=now)
    t("ts_hour_range", "/coins/iotx/time-series/v2", bucket="hour", start=now - 30 * 86400, end=now)
    t("ts_v1", "/coins/iotx/time-series/v1", bucket="day", start=T0, end=now)
    t("topic_ts", "/topic/iotex/time-series/v2", bucket="day", start=T0, end=now)
    json.dump(res, open(OUT + "/_probe.json", "w"), ensure_ascii=False, indent=1)


F = ("interactions", "posts_created", "posts_active", "contributors_active", "contributors_created", "sentiment", "spam", "social_dominance", "galaxy_score", "alt_rank",
     "circulating_supply", "market_cap", "market_dominance", "close")


def save_parts(name, res, per):
    """Частинами по per монет: файл за рік на всі монети важить понад 100 МБ, а GitHub таких не приймає (11.12.2026: саме так утрачено перший збір)."""
    ks = sorted(res)
    for k in range(0, max(len(ks), 1), per):
        save("%s_%d" % (name, k // per), {x: res[x] for x in ks[k:k + per]})


def hourx():
    """Спроба взяти погодинні ряди за 365 діб (окремий файл lc_hourx → гілка bt-lchx). Якщо перші 5 монет дають не більше 90 діб — зупиняється, щоб не палити квоту."""
    hour(days=365, name="lc_hourx", probe=5, per=100)


def hour(days=90, name="lc_hour", probe=0, per=0):
    """Погодинні ряди за останні 90 діб (скільки віддасть план) для монет, уже зіставлених у lc_hist (/tmp/lc_ids.json.gz, гілка bt-lc). Вихід lc_hour.json.gz → гілка bt-lch."""
    ids = {s: v["id"] for s, v in json.load(gzip.open("/tmp/lc_ids.json.gz", "rt")).items()}; now = int(time.time()); res = {}
    try:
        for n, (s, cid) in enumerate(sorted(ids.items())):
            if LOG["429"] >= 20:
                print("денний ліміт запитів — зупиняюсь, зібране збережено", flush=True); break
            if probe and n == probe and max((len(v["t"]) for v in res.values()), default=0) <= 2200:
                print("план віддає не більше 90 діб погодинних даних — зупиняюсь", flush=True); break
            d = get("/coins/%s/time-series/v2" % cid, bucket="hour", start=now - days * 86400, end=now); rows = (d or {}).get("data") or []
            if rows:
                res[s] = {"id": cid, "f": list(F), "t": [r["time"] for r in rows], "v": [[(float(r[k]) if r.get(k) is not None else None) for k in F] for r in rows]}
            if n % 40 == 39:
                (save_parts(name, res, per) if per else save(name, res)); print(n + 1, "із", len(ids), "з рядами", len(res), "годин у останньому", len(rows), {k: v for k, v in LOG.items() if k != "last_err"}, flush=True)
    except RuntimeError:
        print("стеля запитів на запуск", flush=True)
    (save_parts(name, res, per) if per else save(name, res)); print("готово:", len(res), {k: v for k, v in LOG.items() if k != "last_err"}, flush=True)


def run():
    """Денні ряди з 01.10.2023 для монет із research/replay/cg3_targets.json.gz; зіставлення за ціною з Binance (медіана відношення в межах 10%)."""
    import math
    T = json.load(gzip.open("research/replay/cg3_targets.json.gz", "rt")); now = int(time.time()); by = {}; pg = 0
    while pg < 12:
        d = get("/coins/list/v2", limit=1000, page=pg); L = (d or {}).get("data") or []
        for c in L:
            by.setdefault(str(c.get("symbol") or "").lower(), []).append((c.get("market_cap_rank") or 10 ** 9, c["id"]))
        if len(L) < 1000:
            break
        pg += 1
    print("монет у LunarCrush:", sum(len(v) for v in by.values()), "| цілей", len(T), flush=True)
    res = {}; miss = []
    try:
        for n, t in enumerate(T):
            hit = None
            for _, cid in sorted(by.get(t["base"], []))[:3]:
                d = get("/coins/%s/time-series/v2" % cid, bucket="day", start=T0, end=now); rows = (d or {}).get("data") or []
                if not rows:
                    continue
                px = {time.strftime("%Y-%m-%d", time.gmtime(r["time"])): float(r["close"]) for r in rows if r.get("close")}
                com = sorted(set(px) & set(t["daily"]))
                if len(com) < 10:
                    continue
                rr = sorted(px[k] * t["mult"] / t["daily"][k] for k in com); med = rr[len(rr) // 2]
                if abs(math.log(med)) >= math.log(1.1):
                    continue
                hit = {"id": cid, "ratio": med, "mult": t["mult"], "f": list(F), "t": [r["time"] for r in rows],
                       "v": [[(float(r[k]) if r.get(k) is not None else None) for k in F] for r in rows]}
                break
            if hit:
                res[t["s"]] = hit
            else:
                miss.append(t["s"])
            if n % 40 == 39:
                save("lc_hist", res); print(n + 1, "із", len(T), "знайдено", len(res), {k: v for k, v in LOG.items() if k != "last_err"}, flush=True)
    except RuntimeError:
        print("стеля запитів на запуск", flush=True)
    save("lc_hist", res); json.dump({"missing": miss, "found": len(res)}, open(OUT + "/_missing.json", "w"))
    print("готово: знайдено", len(res), "не знайдено", len(miss), {k: v for k, v in LOG.items() if k != "last_err"}, flush=True)


if __name__ == "__main__":
    if not KEY:
        print("LUNARCRUSH_KEY не задано: додайте секрет у GitHub → Settings → Secrets and variables → Actions"); json.dump({"err": "no key"}, open(OUT + "/_probe.json", "w")); sys.exit(0)
    {"probe": probe, "run": run, "hour": hour, "hourx": hourx}[sys.argv[1] if len(sys.argv) > 1 else "probe"]()
    json.dump(dict(LOG, finished=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())), open(OUT + "/_log.json", "w"))
