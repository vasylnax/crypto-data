"""TVL з DefiLlama для монет із ф'ючерсами Binance (research/HYPOTHESES.md: TVL, 11.12.2026). Вихід /tmp/tvl/tvl.json.gz, stables.json → гілка bt-tvl.
Зіставлення з монетою — за ідентифікатором CoinGecko (bt-cg3: /tmp/cg3_hist.json.gz)."""
import gzip, json, os, re, time, urllib.request

OUT = "/tmp/tvl"; os.makedirs(OUT, exist_ok=True); LOG = {"req": 0, "fail": 0, "last_err": ""}


def get(url):
    for k in range(3):
        LOG["req"] += 1
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "crypto-data research", "Accept": "application/json"}), timeout=90) as r:
                return json.loads(r.read())
        except Exception as e:  # noqa: BLE001
            LOG["last_err"] = "%s %s" % (type(e).__name__, str(e)[:120]); time.sleep(3 + 3 * k)
    LOG["fail"] += 1
    return None


def main():
    J = json.load(gzip.open("/tmp/cg3_hist.json.gz", "rt")); sym = {}
    for s, v in J.items():
        if v.get("id"):
            sym.setdefault(v["id"], s)
    res = {}; lite = get("https://api.llama.fi/lite/protocols2") or {}; cand = []
    for p in lite.get("parentProtocols") or []:
        if p.get("gecko_id") in sym:
            cand.append((sym[p["gecko_id"]], re.sub(r"[^a-z0-9]+", "-", p["name"].lower()).strip("-")))
    seen = {c[0] for c in cand}
    for p in get("https://api.llama.fi/protocols") or []:
        s = sym.get(p.get("gecko_id"))
        if s and s not in seen and not p.get("parentProtocol") and (p.get("tvl") or 0) >= 1e6:
            seen.add(s); cand.append((s, p["slug"]))
    print("протоколів до збору:", len(cand), flush=True)
    for n, (s, slug) in enumerate(cand):
        d = get("https://api.llama.fi/protocol/" + slug); rows = (d or {}).get("tvl") or []
        if len(rows) >= 60:
            res[s] = {"kind": "protocol", "slug": slug, "d": [int(r["date"]) // 86400 for r in rows], "v": [round(float(r.get("totalLiquidityUSD") or 0)) for r in rows]}
        time.sleep(0.4)
        if n % 25 == 24:
            print(n + 1, "із", len(cand), "з історією", len(res), LOG, flush=True)
    for c in get("https://api.llama.fi/v2/chains") or []:
        s = sym.get(c.get("gecko_id"))
        if s and s not in res and (c.get("tvl") or 0) >= 1e6:
            rows = get("https://api.llama.fi/v2/historicalChainTvl/" + urllib.request.quote(c["name"])) or []
            if len(rows) >= 60:
                res[s] = {"kind": "chain", "slug": c["name"], "d": [int(r["date"]) // 86400 for r in rows], "v": [round(float(r.get("tvl") or 0)) for r in rows]}
            time.sleep(0.4)
    st = get("https://stablecoins.llama.fi/stablecoincharts/all") or []
    json.dump({"d": [int(r["date"]) // 86400 for r in st], "v": [round(float((r.get("totalCirculatingUSD") or {}).get("peggedUSD") or 0)) for r in st]}, open(OUT + "/stables.json", "w"))
    with gzip.open(OUT + "/tvl.json.gz", "wt") as f:
        json.dump(res, f, separators=(",", ":"))
    json.dump(dict(LOG, n=len(res), finished=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())), open(OUT + "/_log.json", "w"))
    print("готово: монет із TVL", len(res), "з них мереж", sum(v["kind"] == "chain" for v in res.values()), "стейблкоїни, днів:", len(st), LOG)


if __name__ == "__main__":
    main()
