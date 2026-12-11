"""Розвідка безкоштовних джерел: Google Trends (через pytrends, неофіційно), DefiLlama (стейблкоїни, DEX, перпи, TVL), OKX (ratio натовпу). Лише перевірка доступності й формату."""
import json, os, time, urllib.request

OUT = "/tmp/fp"; os.makedirs(OUT, exist_ok=True); res = {}


def get(u, timeout=40):
    with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 crypto-data research", "Accept": "application/json"}), timeout=timeout) as r:
        return json.loads(r.read())


def t(name, f):
    try:
        res[name] = f()
    except Exception as e:  # noqa: BLE001
        res[name] = "ERR %s %s" % (type(e).__name__, str(e)[:160])
    print(name, json.dumps(res[name], ensure_ascii=False, default=str)[:600], flush=True)


def trends():
    from pytrends.request import TrendReq
    py = TrendReq(hl="en-US", tz=0, timeout=(10, 30)); out = {}
    for kw in ("iotex", "pepe coin", "arc crypto"):
        py.build_payload([kw], timeframe="today 5-y"); d = py.interest_over_time(); out[kw] = {"n": len(d), "first": str(d.index[0]) if len(d) else None, "last": str(d.index[-1]) if len(d) else None, "tail": d[kw].tail(4).tolist() if len(d) else None}
        time.sleep(8)
    py.build_payload(["iotex"], timeframe="today 3-m"); d = py.interest_over_time(); out["iotex_3m_daily"] = {"n": len(d), "tail": d["iotex"].tail(5).tolist() if len(d) else None}
    return out


t("trends", trends)
t("llama_stables", lambda: (lambda d: {"n": len(d), "first": d[0].get("date"), "last": d[-1].get("date"), "keys": list(d[-1])[:6]})(get("https://stablecoins.llama.fi/stablecoincharts/all")))
t("llama_dex", lambda: (lambda d: {"keys": list(d)[:10], "chart_n": len(d.get("totalDataChart") or []), "protocols": len(d.get("protocols") or [])})(get("https://api.llama.fi/overview/dexs?excludeTotalDataChartBreakdown=true")))
t("llama_perps", lambda: (lambda d: {"chart_n": len(d.get("totalDataChart") or []), "protocols": len(d.get("protocols") or [])})(get("https://api.llama.fi/overview/derivatives?excludeTotalDataChartBreakdown=true")))
t("llama_protocols", lambda: (lambda d: {"n": len(d), "with_gecko": sum(1 for x in d if x.get("gecko_id")), "sample": {k: d[0].get(k) for k in ("name", "slug", "gecko_id", "tvl", "symbol")}})(get("https://api.llama.fi/protocols")))
t("llama_protocol_tvl", lambda: (lambda d: {"tvl_n": len(d.get("tvl") or []), "first": (d.get("tvl") or [{}])[0].get("date")})(get("https://api.llama.fi/protocol/aave")))
t("okx_ratio_1d", lambda: (lambda d: {"code": d.get("code"), "n": len(d.get("data") or []), "first": (d.get("data") or [[None]])[-1], "last": (d.get("data") or [[None]])[0]})(get("https://www.okx.com/api/v5/rubik/stat/contracts/long-short-account-ratio-contract?instId=IOTX-USDT-SWAP&period=1D&limit=100")))
t("okx_ratio_1h", lambda: (lambda d: {"code": d.get("code"), "n": len(d.get("data") or [])})(get("https://www.okx.com/api/v5/rubik/stat/contracts/long-short-account-ratio-contract?instId=IOTX-USDT-SWAP&period=1H&limit=100")))
json.dump(res, open(OUT + "/_probe.json", "w"), ensure_ascii=False, indent=1, default=str)
