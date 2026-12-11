"""CoinGlass API v4 (ключ — лише секрет GitHub COINGLASS_KEY; план Hobbyist: інтервал від 4 год, 30 запитів на хвилину).
Режими: probe — чи працює ключ; coin — повний розбір однієї монети CGL_SYM (OI по біржах, ліквідації, фандинг, лонг/шорт, тейкери; історія 4 год × 1000 = 166 діб).
Вихід: /tmp/cgl → гілка bt-cgl."""
import json, os, sys, time, urllib.error, urllib.parse, urllib.request

KEY = os.environ.get("COINGLASS_KEY", ""); BASE = "https://open-api-v4.coinglass.com"; OUT = "/tmp/cgl"; os.makedirs(OUT, exist_ok=True); LOG = {"req": 0, "err": 0}
EX = "Binance,OKX,Bybit,Gate,Bitget,HTX,MEXC,Hyperliquid,KuCoin,BingX"


def get(path, **q):
    time.sleep(2.2); LOG["req"] += 1
    url = BASE + path + ("?" + urllib.parse.urlencode(q) if q else "")
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"CG-API-KEY": KEY, "accept": "application/json", "User-Agent": "altbot"}), timeout=30) as r:
            d = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        LOG["err"] += 1; return {"_err": "HTTP %s %s" % (e.code, e.read().decode()[:200])}
    except Exception as e:  # noqa: BLE001
        LOG["err"] += 1; return {"_err": "%s %s" % (type(e).__name__, str(e)[:160])}
    if str(d.get("code")) != "0":
        LOG["err"] += 1; return {"_err": "code %s %s" % (d.get("code"), str(d.get("msg"))[:200])}
    return d.get("data")


def probe():
    d = get("/api/futures/supported-coins"); ok = isinstance(d, list)
    res = {"ok": ok, "coins": len(d) if ok else 0, "sample": d[:8] if ok else d}; print(json.dumps(res)[:400]); json.dump(res, open(OUT + "/_probe.json", "w"))


def coin():
    sym = os.environ.get("CGL_SYM", "SYN").upper(); pair = sym + "USDT"; res = {"sym": sym, "t": int(time.time() * 1000)}

    def t(name, f):
        res[name] = f(); x = res[name]; print(name, (len(x) if isinstance(x, list) else ""), json.dumps(x, ensure_ascii=False)[:300], flush=True)
    sc = get("/api/futures/supported-coins"); res["supported"] = (sym in sc) if isinstance(sc, list) else sc; print("supported", res["supported"], flush=True)
    t("oi_exchanges", lambda: get("/api/futures/open-interest/exchange-list", symbol=sym))
    for rg in ("1h", "4h", "12h", "24h"):
        t("liq_ex_" + rg, lambda rg=rg: get("/api/futures/liquidation/exchange-list", symbol=sym, range=rg))
    t("oi_coin_4h", lambda: get("/api/futures/open-interest/aggregated-history", symbol=sym, interval="4h", limit=1000, unit="coin"))
    t("oi_usd_4h", lambda: get("/api/futures/open-interest/aggregated-history", symbol=sym, interval="4h", limit=1000, unit="usd"))
    t("liq_4h", lambda: get("/api/futures/liquidation/aggregated-history", exchange_list=EX, symbol=sym, interval="4h", limit=1000))
    t("liq_binance_4h", lambda: get("/api/futures/liquidation/aggregated-history", exchange_list="Binance", symbol=sym, interval="4h", limit=1000))
    t("fund_4h", lambda: get("/api/futures/funding-rate/oi-weight-history", symbol=sym, interval="4h", limit=1000))
    t("taker_4h", lambda: get("/api/futures/aggregated-taker-buy-sell-volume/history", exchange_list=EX, symbol=sym, interval="4h", limit=1000))
    for ex in ("Binance", "Bybit", "OKX"):
        p = pair if ex != "OKX" else "%s-USDT-SWAP" % sym
        t("crowd_%s_4h" % ex, lambda ex=ex, p=p: get("/api/futures/global-long-short-account-ratio/history", exchange=ex, symbol=p, interval="4h", limit=1000))
        t("toppos_%s_4h" % ex, lambda ex=ex, p=p: get("/api/futures/top-long-short-position-ratio/history", exchange=ex, symbol=p, interval="4h", limit=1000))
    t("topacc_Binance_4h", lambda: get("/api/futures/top-long-short-account-ratio/history", exchange="Binance", symbol=pair, interval="4h", limit=1000))
    for name, path, q in (("fund_exchanges", "/api/futures/funding-rate/exchange-list", {"symbol": sym}), ("liq_map", "/api/futures/liquidation/aggregated-map", {"symbol": sym, "range": "1d"}),
                          ("liq_heatmap", "/api/futures/liquidation/aggregated-heatmap/model1", {"symbol": sym, "range": "3d"}), ("spot_taker_4h", "/api/spot/aggregated-taker-buy-sell-volume/history", {"exchange_list": "Binance,OKX,Bybit,Gate", "symbol": sym, "interval": "4h", "limit": 1000}),
                          ("markets", "/api/futures/pairs-markets", {"symbol": sym})):
        t(name, lambda path=path, q=q: get(path, **q))           # шляхи з назв сторінок документації; якщо не такі або не для цього плану — запишеться помилка
    json.dump(res, open("%s/coin_%s.json" % (OUT, sym), "w"), ensure_ascii=False)


if __name__ == "__main__":
    if not KEY:
        print("COINGLASS_KEY не задано: GitHub → Settings → Secrets and variables → Actions"); json.dump({"err": "no key"}, open(OUT + "/_probe.json", "w")); sys.exit(0)
    {"probe": probe, "coin": coin}[sys.argv[1] if len(sys.argv) > 1 else "probe"]()
    json.dump(dict(LOG, finished=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())), open(OUT + "/_log.json", "w")); print(LOG)
