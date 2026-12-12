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


def probe3():
    """11.12.2026: що ще є в плані Analyst, чого ми не брали — глибина спот-ринків, деривативи по всіх біржах, погодинний DEX, власники, емісія (FDV), увага."""
    res = {}; now = int(time.time()); D = 86400; cid = os.environ.get("CG_COIN", "synapse-2"); addr = os.environ.get("CG_ADDR", "0x0f2d719407fdbeff09d87557abb7232601fd9f29")

    def t(name, path, keep=None, **q):
        d = get(path, **q); res[name] = (keep(d) if keep else shape(d)) if d is not None else "ERR " + LOG["last_err"]; print(name, json.dumps(res[name], ensure_ascii=False)[:1800], flush=True); return d
    t("tickers_depth", "/coins/%s/tickers" % cid, depth="true", keep=lambda d: {"n": len(d.get("tickers", [])), "rows": [{k: x.get(k) for k in ("base", "target", "volume", "bid_ask_spread_percentage", "cost_to_move_up_usd", "cost_to_move_down_usd", "trust_score")} | {"ex": x["market"]["name"]} for x in d.get("tickers", [])[:12]]})
    t("derivatives", "/derivatives", keep=lambda d: {"n": len(d), "keys": sorted(d[0]) if d else [], "syn": [x for x in d if str(x.get("index_id", "")).upper() == "SYN"][:12], "markets": len({x.get("market") for x in d})})
    t("deriv_exchanges", "/derivatives/exchanges", per_page=100, keep=lambda d: {"n": len(d), "top": [(x.get("name"), x.get("open_interest_btc"), x.get("number_of_perpetual_pairs")) for x in d[:8]]})
    t("markets_bulk", "/coins/markets", vs_currency="usd", ids="%s,pepe,arbitrum,iotex" % cid, keep=lambda d: [{k: x.get(k) for k in ("id", "market_cap", "fully_diluted_valuation", "circulating_supply", "total_supply", "max_supply", "market_cap_rank")} for x in d])
    t("coin_full", "/coins/%s" % cid, localization="false", tickers="false", market_data="false", community_data="true", developer_data="true", sparkline="false",
      keep=lambda d: {k: d.get(k) for k in ("watchlist_portfolio_users", "sentiment_votes_up_percentage", "sentiment_votes_down_percentage", "market_cap_rank", "community_data", "public_notice", "additional_notices", "status_updates", "genesis_date", "categories")})
    t("supply_breakdown", "/coins/%s/supply_breakdown" % cid); t("circ_chart", "/coins/%s/circulating_supply_chart" % cid, days="30"); t("total_supply_chart", "/coins/%s/total_supply_chart" % cid, days="30")
    t("mc_hourly_90d", "/coins/%s/market_chart" % cid, vs_currency="usd", days="90", keep=lambda d: {k: [len(v), v[:1], v[-1:]] for k, v in d.items()})
    t("gainers", "/coins/top_gainers_losers", vs_currency="usd", duration="24h", keep=lambda d: {k: [(x.get("symbol"), round(x.get("usd_24h_change") or 0, 1)) for x in v[:6]] for k, v in d.items()})
    t("trending", "/search/trending", keep=lambda d: [x["item"]["symbol"] for x in d.get("coins", [])]); t("new_coins", "/coins/list/new", keep=lambda d: {"n": len(d), "first": d[:2]})
    base = "/onchain/networks/eth/tokens/%s" % addr
    t("oc_info", base + "/info", keep=lambda d: (d.get("data") or {}).get("attributes"))
    t("oc_top_holders", base + "/top_holders", holders="20"); t("oc_holders_chart_max", base + "/holders_chart", days="max", keep=lambda d: (lambda L: {"n": len(L), "first": L[:1], "last": L[-1:]})((((d.get("data") or {}).get("attributes") or {}).get("token_holders_list") or [])))
    t("oc_pools", base + "/pools", keep=lambda d: [{k: (x.get("attributes") or {}).get(k) for k in ("name", "reserve_in_usd", "locked_liquidity_percentage", "pool_created_at")} | {"vol24": ((x.get("attributes") or {}).get("volume_usd") or {}).get("h24"), "tx24": ((x.get("attributes") or {}).get("transactions") or {}).get("h24")} for x in (d.get("data") or [])[:5]])
    for tf, agg, back in (("hour", 1, 0), ("hour", 1, 400), ("hour", 1, 900), ("minute", 5, 0), ("minute", 5, 200)):
        d = get(base + "/ohlcv/%s" % tf, aggregate=agg, limit=1000, **({"before_timestamp": now - back * D} if back else {})); L = (((d or {}).get("data") or {}).get("attributes") or {}).get("ohlcv_list") or []
        res["oc_ohlcv_%s_%d" % (tf, back)] = {"n": len(L), "first": L[-1] if L else None, "last": L[0] if L else None, "err": "" if d else LOG["last_err"]}; print("oc_ohlcv", tf, back, res["oc_ohlcv_%s_%d" % (tf, back)], flush=True)
    t("oc_trades_big", base + "/trades", trade_volume_in_usd_greater_than="2000", keep=lambda d: {"n": len(d.get("data") or []), "sample": [(x.get("attributes") or {}) for x in (d.get("data") or [])[:2]]})
    t("ex_tickers_binance", "/exchanges/binance/tickers", coin_ids=cid, depth="true", keep=lambda d: [{k: x.get(k) for k in ("base", "target", "volume", "bid_ask_spread_percentage", "cost_to_move_up_usd", "cost_to_move_down_usd")} for x in d.get("tickers", [])[:4]])
    t("key", "/key")
    json.dump(res, open(OUT + "/_probe3.json", "w"), ensure_ascii=False, indent=1)


def dexh():
    """Погодинні ціна й обсяг на DEX (головна мережа монети) від 01.10.2023. Вхід: /tmp/x_dex.json.gz (гілка bt-cg3x). CG_SHARD=k/n → dexh_k.json.gz: {монета: {net, addr, t, c, v}}."""
    X = json.load(gzip.open("/tmp/x_dex.json.gz", "rt")); k, nsh = (int(x) for x in os.environ.get("CG_SHARD", "0/1").split("/")); syms = [s for i, s in enumerate(sorted(X)) if i % nsh == k]; res = {}; t0 = time.time()
    for n, s in enumerate(syms):
        best = None
        for net, v in X[s].items():
            vol = sum(float(r[2] or 0) for r in v.get("ohlcv") or [])
            if v.get("addr") and (best is None or vol > best[0]):
                best = (vol, net, v["addr"])
        if not best or best[0] <= 0:
            continue
        _, net, addr = best; rows = {}; before = int(time.time())
        M5 = os.environ.get("CG_TF") == "minute"; TS = int(time.time()) - 215 * 86400 if M5 else T0      # п'ятихвилинні: останні ~215 діб (один раз, поки діє підписка)
        for _ in range(70 if M5 else 40):
            d = get("/onchain/networks/%s/tokens/%s/ohlcv/%s" % (net, addr, "minute" if M5 else "hour"), aggregate=5 if M5 else 1, limit=1000, before_timestamp=before)
            L = (((d or {}).get("data") or {}).get("attributes") or {}).get("ohlcv_list") or []
            if not L:
                break
            for r in L:
                rows[int(r[0])] = (r[4], r[5])
            lo = min(int(r[0]) for r in L)
            if lo <= TS or lo >= before:
                break
            before = lo
        ts = sorted(x for x in rows if x >= TS)
        if ts:
            res[s] = {"net": net, "addr": addr, "t": ts, "c": [float("%.6g" % rows[x][0]) if rows[x][0] else 0 for x in ts], "v": [round(float(rows[x][1] or 0), 1) for x in ts]}
        if n % 10 == 9 or n == len(syms) - 1:
            with gzip.open("%s/%s_%d.json.gz" % (OUT, "dexm" if os.environ.get("CG_TF") == "minute" else "dexh", k), "wt") as f:
                json.dump(res, f, separators=(",", ":"))
            print(n + 1, "із", len(syms), s, "годин", len(ts), "| монет із рядами", len(res), LOG, round(time.time() - t0), "с", flush=True)


def snap():
    """Знімок «на зараз»: глибина спот-ринків, деривативи по біржах, емісія, тренди; о 00–03 UTC ще топ-власники і головний пул DEX. Вхід: /tmp/cg3_hist.json.gz, /tmp/x_dex.json.gz."""
    H = json.load(gzip.open("/tmp/cg3_hist.json.gz", "rt")); ids = {s: v["id"] for s, v in H.items() if not v.get("dead") and not v.get("inactive")}; now = int(time.time()); S = {"t": now, "depth": {}, "deriv": {}, "sup": {}}
    idl = sorted(set(ids.values())); by = {}
    for i in range(0, len(idl), 200):
        for x in get("/coins/markets", vs_currency="usd", ids=",".join(idl[i:i + 200]), per_page=250) or []:
            by[x["id"]] = [x.get("current_price"), x.get("market_cap"), x.get("circulating_supply"), x.get("total_supply"), x.get("max_supply"), x.get("total_volume")]
    S["sup"] = {s: by[i] for s, i in ids.items() if i in by}
    for n, (s, i) in enumerate(sorted(ids.items())):
        d = get("/coins/%s/tickers" % i, depth="true", order="volume_desc")
        tk = [x for x in (d or {}).get("tickers", []) if not x.get("is_stale") and not x.get("is_anomaly")]
        if tk:
            f = lambda x, q: round(float(x.get(q) or 0))
            S["depth"][s] = {"n": len(tk), "up": sum(f(x, "cost_to_move_up_usd") for x in tk), "dn": sum(f(x, "cost_to_move_down_usd") for x in tk),
                             "top": [[x["market"]["name"][:14], x.get("target"), round(float((x.get("converted_volume") or {}).get("usd") or 0)), round(float(x.get("bid_ask_spread_percentage") or 0), 3), f(x, "cost_to_move_up_usd"), f(x, "cost_to_move_down_usd")] for x in tk[:8]]}
        if n % 100 == 99:
            print("depth", n + 1, len(ids), LOG, flush=True)
    for ex in (get("/derivatives/exchanges/list") or []):
        nm = str(ex.get("name", "")).lower()
        if any(q in nm for q in ("binance (futures)", "bybit (futures)", "okx (futures)", "gate (futures)", "hyperliquid", "bitget futures", "mexc (futures)", "kucoin futures", "bingx", "htx futures")):
            d = get("/derivatives/exchanges/%s" % ex["id"], include_tickers="unexpired") or {}
            S["deriv"][ex["id"]] = {str(x.get("base")): [round(float(x.get("open_interest_usd") or 0)), x.get("funding_rate"), round(float((x.get("converted_volume") or {}).get("usd") or 0))] for x in d.get("tickers", []) if x.get("contract_type") == "perpetual" and str(x.get("target", "")).upper() in ("USDT", "USD", "USDC")}
    tr = get("/search/trending") or {}; S["trending"] = [x["item"].get("symbol") for x in tr.get("coins", [])]
    g = get("/coins/top_gainers_losers", vs_currency="usd", duration="24h") or {}; S["gainers"] = [x.get("symbol") for x in g.get("top_gainers", [])]; S["losers"] = [x.get("symbol") for x in g.get("top_losers", [])]
    if time.gmtime(now).tm_hour < 8 or os.environ.get("CG_FULL") == "1":      # до 08:00 UTC — щоб щоденний ручний запуск о 06:30 UTC теж брав власників
        X = json.load(gzip.open("/tmp/x_dex.json.gz", "rt")); S["hold"] = {}; S["pool"] = {}
        for n, (s, v) in enumerate(sorted(X.items())):
            best = max(((sum(float(r[2] or 0) for r in q.get("ohlcv") or []), net, q.get("addr")) for net, q in v.items() if q.get("addr")), default=None)
            if not best or best[0] <= 0:
                continue
            base = "/onchain/networks/%s/tokens/%s" % (best[1], best[2])
            th = lambda k: ((((get(base + "/top_holders", holders=k) or {}).get("data") or {}).get("attributes") or {}).get("holders")) or []   # noqa: E731
            h = th("40" if best[1] == "solana" else "50") or th("20")                 # «max» API ігнорує й повертає 10; межа 50 (Solana — 40)
            if not S["hold"] and h:
                print("hold: перша монета", s, best[1], "рядків", len(h), flush=True)
            if h:
                S["hold"][s] = [[str(x.get("address"))[:12], x.get("label"), x.get("percentage"), x.get("amount")] for x in h]
            pl = (get(base + "/pools") or {}).get("data") or []
            if pl:
                a = pl[0].get("attributes") or {}; tx = (a.get("transactions") or {}).get("h24") or {}
                S["pool"][s] = [a.get("name"), a.get("reserve_in_usd"), (a.get("volume_usd") or {}).get("h24"), tx.get("buys"), tx.get("sells"), tx.get("buyers"), tx.get("sellers"), sum(float((p.get("attributes") or {}).get("reserve_in_usd") or 0) for p in pl)]
            if n % 100 == 99:
                print("hold", n + 1, len(X), LOG, flush=True)
    os.makedirs(OUT + "/snap", exist_ok=True)
    with gzip.open("%s/snap/%s.json.gz" % (OUT, time.strftime("%Y%m%d_%H", time.gmtime(now))), "wt") as f:
        json.dump(S, f, separators=(",", ":"), ensure_ascii=False)
    print("знімок:", {k: len(v) for k, v in S.items() if isinstance(v, (dict, list))}, LOG, flush=True)


def extra():
    """Додаткові історичні дані для знайдених монет (/tmp/cg3_hist.json.gz з гілки bt-cg3): категорії й контракти, денні обсяги на DEX, історія кількості власників,
    обсяги бірж (Upbit, Bithumb, Binance, …), індекс страху/жадібності, загальна капіталізація."""
    H = json.load(gzip.open("/tmp/cg3_hist.json.gz", "rt")); ids = {s: v["id"] for s, v in H.items()}; now = int(time.time()); D = 86400
    print("монет:", len(ids), flush=True)
    G = {"fng": get("/global/fear_and_greed_chart", days="max"), "mc": get("/global/market_cap_chart", days="max", vs_currency="usd")}; save("x_global", G)
    EV = {}
    for ex in ("upbit", "bithumb", "binance", "gdax", "okex", "bybit_spot", "bitget", "gate", "mxc", "kucoin", "coinone", "binance_futures", "bybit", "okex_swap", "hyperliquid"):
        rows = []; a = T0
        while a < now:
            d = get("/exchanges/%s/volume_chart/range" % ex, **{"from": a, "to": min(a + 31 * D, now)})
            if d is None:
                break
            rows += d; a += 31 * D
        if rows:
            EV[ex] = rows
        print("біржа", ex, len(rows), flush=True)
    save("x_exvol", EV)
    nets = {}; pg = 1
    while pg < 20:
        d = get("/onchain/networks", page=pg); L = (d or {}).get("data") or []
        for x in L:
            ap = (x.get("attributes") or {}).get("coingecko_asset_platform_id")
            if ap:
                nets[ap] = x["id"]
        if len(L) < 100:
            break
        pg += 1
    print("мереж DEX:", len(nets), flush=True)
    CO = {}; DX = {}
    try:
        for n, (s, cid) in enumerate(sorted(ids.items())):
            c = get("/coins/%s" % cid, localization="false", tickers="false", market_data="true", community_data="true", developer_data="false", sparkline="false")
            if not c:
                continue
            md = c.get("market_data") or {}; usd = lambda k: (md.get(k) or {}).get("usd")
            CO[s] = {"id": cid, "categories": c.get("categories"), "platforms": c.get("platforms"), "native": c.get("asset_platform_id"), "genesis": c.get("genesis_date"),
                     "up_pct": c.get("sentiment_votes_up_percentage"), "watch": c.get("watchlist_portfolio_users"), "mc": usd("market_cap"), "fdv": usd("fully_diluted_valuation"),
                     "circ": md.get("circulating_supply"), "total": md.get("total_supply"), "max": md.get("max_supply"), "community": c.get("community_data"),
                     "twitter": (c.get("links") or {}).get("twitter_screen_name")}
            pl = [(k, v) for k, v in (c.get("platforms") or {}).items() if v and k in nets]; pl.sort(key=lambda kv: kv[0] != c.get("asset_platform_id")); rec = {}
            for ap, addr in pl[:3]:
                base = "/onchain/networks/%s/tokens/%s" % (nets[ap], addr); rows = []; before = None
                for _ in range(8):
                    d = get(base + "/ohlcv/day", limit=1000, **({"before_timestamp": before} if before else {}))
                    L = (((d or {}).get("data") or {}).get("attributes") or {}).get("ohlcv_list") or []
                    if not L:
                        break
                    rows += [[x[0], x[4], x[5]] for x in L]; before = min(x[0] for x in L)
                    if before <= T0:
                        break
                h = get(base + "/holders_chart", days="max"); hl = (((h or {}).get("data") or {}).get("attributes") or {}).get("token_holders_list") or []
                if rows or hl:
                    rec[nets[ap]] = {"addr": addr, "ohlcv": rows, "holders": hl}
            if rec:
                DX[s] = rec
            if n % 40 == 39:
                save("x_coins", CO); save("x_dex", DX); print(n + 1, "із", len(ids), "монет з DEX-даними", len(DX), {k: v for k, v in LOG.items() if k != "last_err"}, flush=True)
    except RuntimeError:
        print("стеля запитів на запуск", flush=True)
    save("x_coins", CO); save("x_dex", DX); print("готово: монет", len(CO), "з DEX", len(DX), {k: v for k, v in LOG.items() if k != "last_err"}, flush=True)


def links():
    """Офіційні канали й акаунти монет (Telegram, X, Reddit) і поточні лічильники спільноти — для збору історії каналів через t.me/s."""
    H = json.load(gzip.open("/tmp/cg3_hist.json.gz", "rt")); out = {}
    for n, (s, v) in enumerate(sorted(H.items())):
        c = get("/coins/%s" % v["id"], localization="false", tickers="false", market_data="false", community_data="true", developer_data="false", sparkline="false")
        if not c:
            continue
        L = c.get("links") or {}
        out[s] = {"id": v["id"], "tg": L.get("telegram_channel_identifier"), "x": L.get("twitter_screen_name"), "reddit": L.get("subreddit_url"), "chat": L.get("chat_url"), "ann": L.get("announcement_url"),
                  "community": c.get("community_data"), "watch": c.get("watchlist_portfolio_users")}
        if n % 100 == 99:
            save("x_links", out); print(n + 1, "із", len(H), "з Telegram:", sum(1 for x in out.values() if x["tg"]), flush=True)
    save("x_links", out); print("готово:", len(out), "монет; з Telegram", sum(1 for x in out.values() if x["tg"]), "; з X", sum(1 for x in out.values() if x["x"]), flush=True)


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
    {"probe": probe, "probe2": probe2, "run": run, "extra": extra, "links": links, "probe3": probe3, "dexh": dexh, "snap": snap}[sys.argv[1] if len(sys.argv) > 1 else "probe"]()
    json.dump(dict(LOG, finished=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())), open(OUT + "/_log.json", "w"))
