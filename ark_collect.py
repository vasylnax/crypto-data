"""Arkham API: перекази токенів перед ракетами. Ключ лише зі змінної оточення ARKHAM_KEY (секрет GitHub), у журнал не друкується.
Режими: probe — дешева розвідка формату (типи сутностей, мережі, один токен); run — збір за планом research/ark_plan.json.
Вихід: /tmp/ark (гілка bt-ark). Лічильник кредитів пишеться в _log.json."""
import gzip, json, os, sys, time, urllib.parse, urllib.request

OUT = "/tmp/ark"; os.makedirs(OUT, exist_ok=True)
KEY = os.environ.get("ARKHAM_KEY", ""); BASE = "https://api.arkm.com"
SPENT = {"calls": 0, "rows": 0, "credits": 0}; LAST = [0.0]
BUDGET = int(os.environ.get("ARK_BUDGET", "6000"))          # стеля кредитів на один запуск
COST = {"/transfers/histogram": ("call", 4), "/transfers": ("row", 2), "/token/top_flow": ("call", 10), "/token/holders": ("call", 30),
        "/token/volume": ("call", 3), "/flow": ("call", 3), "/intelligence": ("call", 1), "/chains": ("call", 0), "/tag": ("call", 1)}


def get(path, heavy=True, **q):
    if SPENT["credits"] >= BUDGET:
        raise RuntimeError("budget")
    if heavy:                                                    # важкі адреси: 1 запит на секунду
        time.sleep(max(0.0, 1.1 - (time.time() - LAST[0]))); LAST[0] = time.time()
    url = BASE + path + ("?" + urllib.parse.urlencode({k: v for k, v in q.items() if v is not None}) if q else "")
    req = urllib.request.Request(url, headers={"API-Key": KEY, "User-Agent": "crypto-data research"})
    for k in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                d = json.loads(r.read().decode()); break
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503) and k < 3:
                time.sleep(3 * (k + 1)); continue
            raise RuntimeError("HTTP %d %s" % (e.code, e.read()[:200].decode("utf-8", "replace")))
    kind, c = next((v for p, v in sorted(COST.items(), key=lambda kv: -len(kv[0])) if path.startswith(p)), ("call", 1))
    rows = len(d.get("transfers", d) if isinstance(d, dict) else d) if kind == "row" else 1
    SPENT["calls"] += 1; SPENT["rows"] += rows if kind == "row" else 0; SPENT["credits"] += c * rows
    return d


def save(name, obj):
    with gzip.open("%s/%s.json.gz" % (OUT, name), "wt") as f:
        json.dump(obj, f, separators=(",", ":"))


def shape(x, depth=0):
    """Форма відповіді без значень — щоб побачити формат, не витрачаючи журнал."""
    if isinstance(x, dict):
        return {k: shape(v, depth + 1) for k, v in list(x.items())[:25]} if depth < 4 else "dict"
    if isinstance(x, list):
        return [shape(x[0], depth + 1), "… %d" % len(x)] if x else []
    return type(x).__name__ + ":" + str(x)[:40]


def probe():
    toks = json.load(open("research/chain_tokens.json")); res = {}
    def t(name, f):
        try:
            res[name] = shape(f())
        except Exception as e:  # noqa: BLE001
            res[name] = "ERR " + str(e)[:200]
        print(name, json.dumps(res[name], ensure_ascii=False)[:1500], flush=True)
    t("chains", lambda: get("/chains", heavy=False))
    t("entity_types", lambda: get("/intelligence/entity_types", heavy=False))
    s, v = next((s, v) for s, v in toks.items() if s == "AGTUSDT")
    chain = {"bsc": "bsc", "eth": "ethereum", "base": "base"}[v["net"]]; tok = v["token"]; ev = max(v["events"]) * 3600 * 1000
    t("token_intel", lambda: get("/intelligence/token/%s/%s" % (chain, tok), heavy=False))
    t("top_flow", lambda: get("/token/top_flow/%s/%s" % (chain, tok), timeLast="7d"))
    t("volume", lambda: get("/token/volume/%s/%s" % (chain, tok), timeLast="30d"))
    for name, q in (("hist_to_cex", {"to": "type:cex"}), ("hist_from_cex", {"from": "type:cex"}), ("hist_all", {})):
        t(name, lambda q=q: get("/transfers/histogram", tokens=tok, chains=chain, timeGte=ev - 14 * 86400_000, timeLte=ev + 86400_000, **q))
    t("transfers_to_cex", lambda: get("/transfers", tokens=tok, chains=chain, to="type:cex", timeGte=ev - 3 * 86400_000, timeLte=ev, limit=20, sortKey="usd", sortDir="desc"))
    t("transfers_old", lambda: get("/transfers", tokens=tok, chains=chain, timeGte=ev - 150 * 86400_000, timeLte=ev - 149 * 86400_000, limit=5))
    json.dump({"spent": SPENT, "res": res}, open(OUT + "/_probe.json", "w"), ensure_ascii=False, indent=1)


def probe2():
    """Друга розвідка: гістограма з кроком, глибина історії, пошук токена за назвою, вартість."""
    toks = json.load(open("research/chain_tokens.json")); res = {}; v = toks["AGTUSDT"]; tok = v["token"]; now = int(time.time() * 1000); D = 86400_000
    def t(name, f, raw=False):
        try:
            x = f(); res[name] = x if raw else shape(x)
        except Exception as e:  # noqa: BLE001
            res[name] = "ERR " + str(e)[:300]
        print(name, json.dumps(res[name], ensure_ascii=False)[:900], flush=True)
    for g in ("1h", "1d"):
        t("hist_to_cex_" + g, lambda g=g: get("/transfers/histogram", tokens=tok, chains="bsc", to="type:cex", granularity=g, timeGte=now - 30 * D, timeLte=now))
    t("hist_1h_180d", lambda: (lambda x: {"n": len(x), "first": x[0], "last": x[-1]})(get("/transfers/histogram", tokens=tok, chains="bsc", to="type:cex", granularity="1h", timeGte=now - 180 * D, timeLte=now)), raw=True)
    t("hist_1h_900d", lambda: (lambda x: {"n": len(x), "first": x[0], "last": x[-1]})(get("/transfers/histogram", tokens=tok, chains="bsc", to="type:cex", granularity="1h", timeGte=now - 900 * D, timeLte=now)), raw=True)
    t("hist_from_cex_1d", lambda: (lambda x: {"n": len(x), "sample": x[-3:]})(get("/transfers/histogram", tokens=tok, chains="bsc", **{"from": "type:cex"}, granularity="1d", timeGte=now - 60 * D, timeLte=now)), raw=True)
    t("hist_to_upbit", lambda: (lambda x: {"n": len(x), "sample": x[-3:]})(get("/transfers/histogram", tokens=tok, chains="bsc", to="upbit", granularity="1d", timeGte=now - 60 * D, timeLte=now)), raw=True)
    t("volume_1d", lambda: get("/token/volume/bsc/%s" % tok, timeLast="30d", granularity="1d"))
    t("holders", lambda: get("/token/holders/bsc/%s" % tok))
    for q in ("EVAA", "MYX", "ZetaChain"):
        t("search_" + q, lambda q=q: get("/intelligence/search", heavy=False, query=q))
    t("entity_upbit", lambda: get("/intelligence/entity/upbit", heavy=False))
    for pth in ("/usage", "/account/usage", "/credits"):
        t("usage" + pth, lambda pth=pth: get(pth, heavy=False), raw=True)
    json.dump({"spent": SPENT, "res": res}, open(OUT + "/_probe.json", "w"), ensure_ascii=False, indent=1)


def probe3():
    """Що саме рахує /token/volume і наскільки глибока історія."""
    res = {}; D = 86400_000
    def t(name, f):
        try:
            res[name] = f()
        except Exception as e:  # noqa: BLE001
            res[name] = "ERR " + str(e)[:300]
        print(name, json.dumps(res[name], ensure_ascii=False)[:700], flush=True)
    sr = get("/intelligence/search", heavy=False, query="MYX"); tok = next(m["value"] for m in sr["bestMatches"] if m["type"] == "token"); res["myx"] = tok; print(json.dumps(tok)[:600])
    dep = tok["deployments"][0]; chain, addr = dep.get("chain"), dep.get("address")
    for g, last in (("1d", "30d"), ("1d", "365d"), ("1d", "1000d"), ("1h", "7d"), ("1h", "90d")):
        t("vol_%s_%s" % (g, last), lambda g=g, last=last: (lambda x: {"n": len(x), "first": x[0], "last3": x[-3:]})(get("/token/volume/%s/%s" % (chain, addr), timeLast=last, granularity=g)))
    v = get("/token/volume/%s/%s" % (chain, addr), timeLast="30d", granularity="1d"); day = sorted(v, key=lambda x: -x["inUSD"])[0]; res["big_day"] = day; print("big day", day)
    t0 = int(time.mktime(time.strptime(day["time"][:10], "%Y-%m-%d"))) * 1000
    for nm, q in (("to_cex", {"to": "type:cex"}), ("from_cex", {"from": "type:cex"}), ("all", {})):
        t("sum_" + nm, lambda q=q: (lambda x: {"rows": len(x["transfers"]), "usd": round(sum(float(r.get("historicalUSD") or 0) for r in x["transfers"])), "count": x.get("count")})(get("/transfers", tokens=addr, chains=chain, timeGte=t0, timeLte=t0 + D, limit=100, sortKey="usd", sortDir="desc", **q)))
    t("hist_base", lambda: get("/transfers/histogram", base=addr, chains=chain, granularity="1d", timeLast="30d"))
    t("hist_tokens_last", lambda: get("/transfers/histogram", tokens=addr, chains=chain, granularity="1d", timeLast="30d"))
    json.dump({"spent": SPENT, "res": res}, open(OUT + "/_probe.json", "w"), ensure_ascii=False, indent=1)


def run():
    """Добові потоки на біржі та з бірж для монет із research/ark_plan.json. Вихід: flows.json.gz {монета: {token, flows: {мережа: [[доба, in, out], …]}}}."""
    plan = json.load(open("research/ark_plan.json")); out = {}; miss = []
    for k, it in enumerate(plan):
        try:
            sr = get("/intelligence/search", heavy=False, query=it["q"])
            tok = next((m["value"] for m in sr.get("bestMatches", []) if m.get("type") == "token" and str(m["value"].get("symbol", "")).lower() == it["q"].lower() and m["value"].get("deployments")), None)
            if not tok:
                miss.append(it["sym"]); continue
            fl = {}
            want = [x for x in os.environ.get("ARK_CHAINS", "ethereum").split(",") if x]                 # основна мережа першою: у SYN перші три розгортання — дрібні (менше 1% емісії)
    deps = sorted([d for d in tok["deployments"] if d.get("chain") in want], key=lambda d: want.index(d["chain"])) or tok["deployments"][:2]
    for dep in deps:
                try:
                    v = get("/token/volume/%s/%s" % (dep["chain"], dep["address"]), timeLast="1100d", granularity="1d")
                    fl[dep["chain"]] = [[x["time"][:10], round(x.get("inUSD") or 0), round(x.get("outUSD") or 0)] for x in v]
                except Exception as e:  # noqa: BLE001
                    if "budget" in str(e):
                        raise
            out[it["sym"]] = {"name": tok.get("name"), "price": tok.get("price"), "deps": [[d.get("chain"), d.get("address")] for d in tok["deployments"][:3]], "flows": fl}
        except RuntimeError as e:
            if "budget" in str(e):
                print("ліміт кредитів на запуск", flush=True); break
            miss.append(it["sym"])
        except Exception:  # noqa: BLE001
            miss.append(it["sym"])
        if k % 40 == 0:
            print(k, len(out), len(miss), SPENT, flush=True)
    save("flows", {"t": int(time.time()), "tokens": out, "missing": miss}); print("готово: знайдено", len(out), "не знайдено", len(miss), SPENT)


def token():
    """Розбір однієї монети: ARK_SYM (напр. IOTX). Потоки на біржі та з бірж (60 діб по добі, 7 діб по годині), топ-потоки за 7 діб,
    топ-власники, найбільші перекази на біржі та з бірж за 7 діб. Мітки витрачаються лише на search, top_flow, holders, transfers."""
    sym = os.environ.get("ARK_SYM", "IOTX"); D = 86400_000; now = int(time.time() * 1000); res = {"sym": sym, "t": now}
    def t(name, f):
        try:
            res[name] = f()
        except Exception as e:  # noqa: BLE001
            res[name] = "ERR " + str(e)[:300]
        print(name, json.dumps(res[name], ensure_ascii=False)[:400], flush=True)
    t("chains", lambda: get("/chains", heavy=False))
    sr = get("/intelligence/search", heavy=False, query=sym)
    tok = next((m["value"] for m in sr.get("bestMatches", []) if m.get("type") == "token" and str(m["value"].get("symbol", "")).lower() == sym.lower() and m["value"].get("deployments")), None)
    if not tok:
        res["err"] = "token not found"; save("token_" + sym, res); print("не знайдено"); return
    res["token"] = {k: tok.get(k) for k in ("id", "name", "symbol", "price", "deployments")}; print("token", json.dumps(res["token"])[:600], flush=True)
    want = [x for x in os.environ.get("ARK_CHAINS", "ethereum").split(",") if x]                 # основна мережа першою: у SYN перші три розгортання — дрібні (менше 1% емісії)
    deps = sorted([d for d in tok["deployments"] if d.get("chain") in want], key=lambda d: want.index(d["chain"])) or tok["deployments"][:2]
    for dep in deps:
        chain, addr = dep.get("chain"), dep.get("address")
        if not chain or not addr:
            continue
        t(chain + "_vol_1d", lambda: [[x["time"][:10], round(x.get("inUSD") or 0), round(x.get("outUSD") or 0)] for x in get("/token/volume/%s/%s" % (chain, addr), timeLast="60d", granularity="1d")])
        t(chain + "_vol_1h", lambda: [[x["time"][:13], round(x.get("inUSD") or 0), round(x.get("outUSD") or 0)] for x in get("/token/volume/%s/%s" % (chain, addr), timeLast="7d", granularity="1h")])
        t(chain + "_top7", lambda: get("/token/top_flow/%s/%s" % (chain, addr), timeLast="7d"))
        t(chain + "_holders", lambda: get("/token/holders/%s/%s" % (chain, addr)))
        for nm, q in (("to_cex", {"to": "type:cex"}), ("from_cex", {"from": "type:cex"})):
            t(chain + "_" + nm, lambda q=q: get("/transfers", tokens=addr, chains=chain, timeGte=now - 7 * D, timeLte=now, limit=20, sortKey="usd", sortDir="desc", **q))
    save("token_" + sym, res); print("готово", SPENT)


if __name__ == "__main__":
    if not KEY:
        print("ARKHAM_KEY не задано: додайте секрет у GitHub → Settings → Secrets → Actions"); json.dump({"err": "no key"}, open(OUT + "/_probe.json", "w")); sys.exit(0)
    {"probe": probe, "probe2": probe2, "probe3": probe3, "run": run, "token": token}[sys.argv[1] if len(sys.argv) > 1 else "probe"]()
    json.dump({"finished": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "spent": SPENT}, open(OUT + "/_log.json", "w"))
