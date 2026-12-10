"""CoinGecko Pro (план Analyst): денна ціна й капіталізація з 01.10.2023 для всіх криптомонет Binance-ф'ючерсів, включно зі знятими з CoinGecko (status=inactive).
Ключ лише зі змінної оточення COINGECKO_KEY (секрет GitHub), у журнал не друкується. Режими: probe — перевірка ключа і форматів (≈10 запитів); run — збір.
Монета зараховується, якщо ціна CoinGecko × множник збігається з денними закриттями Binance (медіана відношення в межах 10%). Вихід: /tmp/cg3 (гілка bt-cg3)."""
import gzip, json, math, os, sys, time, urllib.error, urllib.parse, urllib.request

OUT = os.environ.get("CG_OUT", "/tmp/cg3"); os.makedirs(OUT, exist_ok=True)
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


def shape(x, depth=0):
    """Стислий опис відповіді: ключі, довжини, приклади — без великих масивів."""
    if isinstance(x, dict):
        return {k: shape(v, depth + 1) for k, v in list(x.items())[:40]} if depth < 3 else "{%d}" % len(x)
    if isinstance(x, list):
        return ["n=%d" % len(x)] + ([shape(x[0], depth + 1)] if x and depth < 3 else [])
    return x if not isinstance(x, str) else x[:60]


def probe2():
    """Що ще дає план Analyst: історичні знімки спільноти, розподіл емісії, обсяги бірж, страх/жадібність, DEX (власники, обсяги, трейдери), деривативи."""
    res = {}; now = int(time.time()); D = 86400

    def t(name, path, **q):
        d = get(path, **q); res[name] = shape(d) if d is not None else "ERR " + LOG["last_err"]; print(name, json.dumps(res[name], ensure_ascii=False)[:1500], flush=True); return d
    t("key", "/key")
    c = t("coin_pepe", "/coins/pepe", localization="false", tickers="false", market_data="false", community_data="true", developer_data="false", sparkline="false")
    for dt in ("01-06-2024", "01-06-2025", "01-12-2026"):
        d = get("/coins/pepe/history", date=dt, localization="false") or {}
        res["hist_" + dt] = {k: d.get(k) for k in ("community_data", "developer_data", "public_interest_stats")}; print("hist", dt, json.dumps(res["hist_" + dt])[:700], flush=True)
    t("supply_breakdown", "/coins/pepe/supply_breakdown"); t("supply_breakdown_arb", "/coins/arbitrum/supply_breakdown")
    t("tickers_iotex", "/coins/iotex/tickers", depth="true")
    for ex in ("upbit", "bithumb", "binance"):
        d = get("/exchanges/%s/volume_chart/range" % ex, **{"from": now - 30 * D, "to": now}); res["exvol_" + ex] = ["n=%d" % len(d), d[:1], d[-1:]] if d else "ERR " + LOG["last_err"]; print("exvol", ex, str(res["exvol_" + ex])[:300], flush=True)
    d = get("/exchanges/upbit/volume_chart/range", **{"from": T0, "to": T0 + 31 * D}); print("exvol upbit 2023", ("n=%d" % len(d)) if d else LOG["last_err"]); res["exvol_upbit_2023"] = len(d) if d else LOG["last_err"]
    d = get("/global/market_cap_chart", days="max", vs_currency="usd"); res["global_mc"] = shape(d) if d else "ERR " + LOG["last_err"]; print("global_mc", str(res["global_mc"])[:400], flush=True)
    d = get("/global/fear_and_greed_chart", days="max"); res["fng"] = shape(d) if d else "ERR " + LOG["last_err"]; print("fng", str(res["fng"])[:500], flush=True)
    t("gainers", "/coins/top_gainers_losers", vs_currency="usd", duration="24h"); t("deriv_underlyings", "/derivatives/underlyings"); t("megafilter", "/coins/megafilter", vs_currency="usd", per_page=5)
    t("news", "/news"); t("insights", "/insights", coin_id="iotex")
    plat = (c or {}).get("platforms") or {}; addr = plat.get("ethereum")
    if addr:
        base = "/onchain/networks/eth/tokens/%s" % addr
        t("oc_token", base); t("oc_pools", base + "/pools"); t("oc_holders_chart_max", base + "/holders_chart", days="max"); t("oc_holders_chart_30", base + "/holders_chart", days="30")
        t("oc_top_holders", base + "/top_holders"); t("oc_top_traders", base + "/top_traders")
        d = get(base + "/ohlcv/day", limit=1000); L = (((d or {}).get("data") or {}).get("attributes") or {}).get("ohlcv_list") or []
        res["oc_ohlcv_day"] = {"n": len(L), "first": L[-1] if L else None, "last": L[0] if L else None, "err": "" if d else LOG["last_err"]}; print("oc_ohlcv_day", res["oc_ohlcv_day"], flush=True)
        d = get(base + "/ohlcv/day", limit=1000, before_timestamp=now - 1000 * D); L = (((d or {}).get("data") or {}).get("attributes") or {}).get("ohlcv_list") or []; print("oc_ohlcv_day older", len(L), flush=True); res["oc_ohlcv_older"] = len(L)
        t("oc_trades", base + "/trades")
    t("oc_trending_search", "/onchain/pools/trending_search"); t("oc_categories", "/onchain/categories")
    json.dump(res, open(OUT + "/_probe2.json", "w"), ensure_ascii=False, indent=1)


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
    {"probe": probe, "probe2": probe2, "run": run}[sys.argv[1] if len(sys.argv) > 1 else "probe"]()
    json.dump(dict(LOG, finished=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())), open(OUT + "/_log.json", "w"))
