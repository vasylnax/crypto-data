"""CoinGecko Pro (план Analyst): денна ціна й капіталізація з 01.10.2023 для всіх криптомонет Binance-ф'ючерсів, включно зі знятими з CoinGecko (status=inactive).
Ключ лише зі змінної оточення COINGECKO_KEY (секрет GitHub), у журнал не друкується. Режими: probe — перевірка ключа і форматів (≈10 запитів); run — збір.
Монета зараховується, якщо ціна CoinGecko × множник збігається з денними закриттями Binance (медіана відношення в межах 10%). Вихід: /tmp/cg3 (гілка bt-cg3)."""
import gzip, json, math, os, sys, time, urllib.error, urllib.parse, urllib.request

OUT = "/tmp/cg3"; os.makedirs(OUT, exist_ok=True)
KEY = os.environ.get("COINGECKO_KEY", ""); BASE = "https://pro-api.coingecko.com/api/v3"
BUDGET = int(os.environ.get("CG_BUDGET", "8000")); LOG = {"req": 0, "429": 0, "fail": 0, "last_err": ""}
T0 = 1696118400                                                           # 01.10.2023


def get(path, **q):
    if LOG["req"] >= BUDGET:
        raise RuntimeError("budget")
    url = BASE + path + ("?" + urllib.parse.urlencode(q) if q else "")
    for k in range(5):
        time.sleep(0.25); LOG["req"] += 1
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"x-cg-pro-api-key": KEY, "Accept": "application/json", "User-Agent": "crypto-data research"}), timeout=60) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            LOG["last_err"] = "HTTP %d %s" % (e.code, e.read()[:160].decode("utf-8", "replace"))
            if e.code == 429:
                LOG["429"] += 1; time.sleep(20 + 20 * k); continue
            if e.code in (400, 401, 403, 404, 422):
                return None
            time.sleep(5)
        except Exception as e:  # noqa: BLE001
            LOG["last_err"] = type(e).__name__; time.sleep(5)
    LOG["fail"] += 1
    return None


def save(name, obj):
    with gzip.open("%s/%s.json.gz" % (OUT, name), "wt") as f:
        json.dump(obj, f, separators=(",", ":"))
    json.dump(dict(LOG, finished=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())), open(OUT + "/_log.json", "w"))


def match(chart, mult, daily):
    px = {time.strftime("%Y-%m-%d", time.gmtime(p[0] / 1000)): p[1] for p in chart.get("prices") or [] if p[1]}
    common = sorted(set(px) & set(daily))
    if len(common) < 10:
        return None
    r = sorted(px[d] * mult / daily[d] for d in common); med = r[len(r) // 2]
    return med if abs(math.log(med)) < math.log(1.1) else None


def lists():
    act = get("/coins/list") or []; ina = get("/coins/list", status="inactive") or []; by = {}
    for c in act + ina:
        by.setdefault((c.get("symbol") or "").lower(), []).append(c["id"])
    return act, ina, by


def probe():
    res = {}; act, ina, by = lists(); res["active"] = len(act); res["inactive"] = len(ina); res["list_err"] = LOG["last_err"] if not act else ""
    print("активних монет:", len(act), "| знятих із CoinGecko:", len(ina), "|", LOG["last_err"] if not act else "ключ працює", flush=True)
    now = int(time.time())
    for nm, cid in (("bitcoin", "bitcoin"), ("iotex", "iotex")) + tuple(("inactive_%d" % k, c["id"]) for k, c in enumerate(ina[:3])):
        ch = get("/coins/%s/market_chart/range" % cid, vs_currency="usd", **{"from": T0, "to": now})
        if not ch:
            res[nm] = "ERR " + LOG["last_err"]; print(nm, cid, res[nm]); continue
        p, m = ch.get("prices") or [], ch.get("market_caps") or []
        res[nm] = {"id": cid, "n_px": len(p), "n_mc": len(m), "mc_nonzero": sum(1 for x in m if x[1]), "first": p[0][0] if p else None, "last": p[-1][0] if p else None,
                   "step_h": round((p[1][0] - p[0][0]) / 3600000, 1) if len(p) > 1 else None}
        print(nm, res[nm], flush=True)
    for nm, path, q in (("supply_chart", "/coins/bitcoin/circulating_supply_chart", {"days": 30}), ("trending", "/search/trending", {}), ("tickers", "/coins/iotex/tickers", {}),
                        ("categories", "/coins/categories/list", {}), ("new", "/coins/list/new", {})):
        d = get(path, **q); res[nm] = (list(d)[:8] if isinstance(d, dict) else len(d)) if d is not None else "ERR " + LOG["last_err"]; print(nm, str(res[nm])[:300], flush=True)
    json.dump(res, open(OUT + "/_probe.json", "w"), indent=1)


def run():
    T = json.load(gzip.open("research/replay/cg3_targets.json.gz", "rt")); act, ina, by = lists(); inaset = {c["id"] for c in ina}
    print("цілей", len(T), "| активних", len(act), "| знятих", len(ina), flush=True)
    res = {}; miss = []; now = int(time.time())
    try:
        for n, t in enumerate(T):
            ids = list(dict.fromkeys(list(t["ids"]) + by.get(t["base"], [])))[:10]; hit = None
            for cid in ids:
                ch = get("/coins/%s/market_chart/range" % cid, vs_currency="usd", **{"from": T0, "to": now})
                if not ch:
                    continue
                med = match(ch, t["mult"], t["daily"])
                if med is None:
                    continue
                hit = {"id": cid, "ratio": med, "mult": t["mult"], "inactive": cid in inaset, "dead": t.get("dead"), "px": ch.get("prices"), "mc": ch.get("market_caps"), "vol": ch.get("total_volumes")}
                break
            if hit:
                res[t["s"]] = hit
            else:
                miss.append(t["s"])
            if n % 50 == 49:
                save("cg3_hist", res); print(n + 1, "із", len(T), "знайдено", len(res), {k: v for k, v in LOG.items() if k != "last_err"}, flush=True)
    except RuntimeError:
        print("стеля запитів на запуск", flush=True)
    save("cg3_hist", res); json.dump({"missing": miss, "found": len(res)}, open(OUT + "/_missing.json", "w"))
    print("готово: знайдено", len(res), "не знайдено", len(miss), "| зі знятих з торгів знайдено", sum(1 for v in res.values() if v.get("dead")), {k: v for k, v in LOG.items() if k != "last_err"}, flush=True)


if __name__ == "__main__":
    if not KEY:
        print("COINGECKO_KEY не задано: додайте секрет у GitHub → Settings → Secrets and variables → Actions"); json.dump({"err": "no key"}, open(OUT + "/_probe.json", "w")); sys.exit(0)
    {"probe": probe, "run": run}[sys.argv[1] if len(sys.argv) > 1 else "probe"]()
    json.dump(dict(LOG, finished=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())), open(OUT + "/_log.json", "w"))
