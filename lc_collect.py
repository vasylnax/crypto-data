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


if __name__ == "__main__":
    if not KEY:
        print("LUNARCRUSH_KEY не задано: додайте секрет у GitHub → Settings → Secrets and variables → Actions"); json.dump({"err": "no key"}, open(OUT + "/_probe.json", "w")); sys.exit(0)
    {"probe": probe}[sys.argv[1] if len(sys.argv) > 1 else "probe"]()
    json.dump(dict(LOG, finished=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())), open(OUT + "/_log.json", "w"))
