"""Ончейн-перекази токенів перед ракетами (BSC/ETH/Base) через публічні RPC. Режими: probe | run.
Вихід: /tmp/chain/*.json.gz (гілка bt-chain)."""
import gzip, json, os, sys, time, urllib.request

OUT = "/tmp/chain"; os.makedirs(OUT, exist_ok=True)
RPC = {"bsc": ["https://bsc-rpc.publicnode.com", "https://bsc.drpc.org", "https://binance.llamarpc.com", "https://1rpc.io/bnb", "https://bsc-dataseed.bnbchain.org",
               "https://bsc.meowrpc.com", "https://rpc.ankr.com/bsc", "https://bsc.blockrazor.xyz", "https://api.zan.top/bsc-mainnet"],
       "eth": ["https://ethereum-rpc.publicnode.com", "https://eth.drpc.org", "https://eth.llamarpc.com", "https://1rpc.io/eth"],
       "base": ["https://base-rpc.publicnode.com", "https://base.drpc.org", "https://mainnet.base.org", "https://1rpc.io/base"]}
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"


def rpc(url, method, params, timeout=40):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0 crypto-data"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        d = json.loads(r.read().decode())
    if "error" in d:
        raise RuntimeError(str(d["error"])[:160])
    return d["result"]


def probe():
    toks = json.load(open("research/chain_tokens.json")); res = {}
    pick = {}
    for s, v in toks.items():
        pick.setdefault(v["net"], []).append((s, v["token"]))
    for net, urls in RPC.items():
        for u in urls:
            r = {}
            try:
                t0 = time.time(); head = int(rpc(u, "eth_blockNumber", []), 16); r["head"] = head; r["ms"] = round((time.time() - t0) * 1000)
                b1 = rpc(u, "eth_getBlockByNumber", [hex(head), False]); b0 = rpc(u, "eth_getBlockByNumber", [hex(head - 100000), False])
                r["sec_per_block"] = round((int(b1["timestamp"], 16) - int(b0["timestamp"], 16)) / 100000, 3)
            except Exception as e:  # noqa: BLE001
                r["err"] = str(e)[:140]; res[net + " " + u] = r; continue
            s, tok = pick[net][0]
            for span, back in ((1000, 0), (5000, 0), (50000, 0), (5000, 5_000_000), (5000, 30_000_000)):
                try:
                    t0 = time.time(); lg = rpc(u, "eth_getLogs", [{"address": tok, "topics": [TRANSFER], "fromBlock": hex(head - back - span), "toBlock": hex(head - back)}], 60)
                    r["logs_%d_back%d" % (span, back)] = [len(lg), round(time.time() - t0, 2)]
                except Exception as e:  # noqa: BLE001
                    r["logs_%d_back%d" % (span, back)] = "ERR " + str(e)[:140]
            res[net + " " + u] = r; print(net, u, r, flush=True)
    json.dump(res, open(OUT + "/_probe.json", "w"), indent=1)


def block_at(u, ts, lo, hi):
    """Найменший блок із часом >= ts (двійковий пошук)."""
    while lo < hi:
        m = (lo + hi) // 2
        if int(call(u, "eth_getBlockByNumber", [hex(m), False])["timestamp"], 16) < ts:
            lo = m + 1
        else:
            hi = m
    return lo


def call(u, method, params, tries=5):
    for k in range(tries):
        try:
            return rpc(u, method, params, 60)
        except Exception as e:  # noqa: BLE001
            msg = str(e)
            if "403" in msg or "range" in msg or "limit" in msg or "exceed" in msg or "too large" in msg.lower():
                raise
            time.sleep(1.5 * (k + 1))
    raise RuntimeError("rpc failed: " + method)


def logs(u, tok, b0, b1, span, cap=300_000):
    out = []; a = b0
    while a <= b1 and len(out) < cap:
        b = min(a + span - 1, b1)
        try:
            lg = call(u, "eth_getLogs", [{"address": tok, "topics": [TRANSFER], "fromBlock": hex(a), "toBlock": hex(b)}])
        except Exception as e:  # noqa: BLE001
            if span > 200 and "403" not in str(e):
                span //= 2; continue
            raise
        for x in lg:
            if len(x.get("topics", [])) >= 3:
                out.append([int(x["blockNumber"], 16), x["topics"][1][-40:], x["topics"][2][-40:], int(x["data"][:66], 16) if len(x["data"]) > 2 else 0])
        a = b + 1; time.sleep(0.05)
    return out


def run():
    toks = json.load(open("research/chain_tokens.json")); t_end = time.time() + 160 * 60; log = {}
    cfg = {"bsc": ("https://bsc-mainnet.nodereal.io/v1/64a9df0874fb4a93b9d0a3849de012d3", 5000), "base": ("https://base-rpc.publicnode.com", 20000), "eth": ("https://ethereum-rpc.publicnode.com", 5000)}
    heads = {}
    for net, (u, _) in cfg.items():
        try:
            h = int(call(u, "eth_blockNumber", []), 16); ht = int(call(u, "eth_getBlockByNumber", [hex(h), False])["timestamp"], 16)
            lo, hi = 1, h                                         # найстаріший блок, з якого вузол ще віддає журнали
            probe_tok = next(v["token"] for v in toks.values() if v["net"] == net)
            while hi - lo > 200_000:
                m = (lo + hi) // 2
                try:
                    rpc(u, "eth_getLogs", [{"address": probe_tok, "topics": [TRANSFER], "fromBlock": hex(m), "toBlock": hex(m + 100)}], 60); hi = m
                except Exception:  # noqa: BLE001
                    lo = m
                time.sleep(0.2)
            ft = int(call(u, "eth_getBlockByNumber", [hex(hi), False])["timestamp"], 16)
            heads[net] = (h, ht, hi, ft); log["_" + net] = {"head": h, "first_block": hi, "days_back": round((ht - ft) / 86400, 1)}
        except Exception as e:  # noqa: BLE001
            log["_" + net] = {"err": str(e)[:200]}
        print(net, log["_" + net], flush=True)
    order = sorted(toks.items(), key=lambda kv: -max(kv[1]["events"]))
    for s, v in order:
        net = v["net"]
        if net != "bsc" or net not in heads or time.time() > t_end:
            log[s] = "skip"; continue
        u, span = cfg[net]; h, ht, fb, ft = heads[net]; evs = sorted(v["events"]); wins = []
        for t in evs:
            ts = t * 3600
            if ts - 72 * 3600 > ft + 3600:
                wins.append(("ev", t, ts - 72 * 3600, min(ts + 6 * 3600, ht - 60)))
            c1 = ts - 12 * 86400; c0 = c1 - 72 * 3600
            if c0 > ft + 3600 and all(abs(c1 - 24 * 3600 - e * 3600) > 5 * 86400 for e in evs):
                wins.append(("ctl", t, c0, c1))
        res = []
        for kind, t, a, b in wins:
            if time.time() > t_end:
                break
            try:
                ba = block_at(u, a, fb, h); bb = block_at(u, b, ba, h)
                lg = logs(u, v["token"], ba, bb, span)
                res.append({"kind": kind, "t": t, "ts0": a, "ts1": b, "b0": ba, "b1": bb, "n": len(lg), "logs": lg})
                print(s, kind, t, "blocks", bb - ba, "logs", len(lg), flush=True)
            except Exception as e:  # noqa: BLE001
                res.append({"kind": kind, "t": t, "err": str(e)[:160]}); print(s, kind, t, "ERR", str(e)[:160], flush=True)
        log[s] = [(r["kind"], r["t"], r.get("n", r.get("err"))) for r in res]
        if res:
            with gzip.open("%s/%s.json.gz" % (OUT, s), "wt") as f:
                json.dump({"s": s, "net": net, "token": v["token"], "wins": res}, f, separators=(",", ":"))
    json.dump({"finished": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "log": log}, open(OUT + "/_log.json", "w"), indent=1)


def depth():
    """Скільки журналів вузли віддають на різній глибині (порожня відповідь = обрізано)."""
    toks = json.load(open("research/chain_tokens.json")); res = {}
    urls = {"bsc": ["https://bsc-rpc.publicnode.com", "https://bsc.publicnode.com", "https://bsc-mainnet.public.blastapi.io", "https://bsc.rpc.blxrbdn.com", "https://bnb.api.onfinality.io/public",
                    "https://bsc-pokt.nodies.app", "https://rpc-bsc.48.club", "https://koge-rpc-bsc.48.club", "https://bsc.therpc.io", "https://public-bsc.nownodes.io", "https://bsc-mainnet.nodereal.io/v1/64a9df0874fb4a93b9d0a3849de012d3"]}
    pick = [(s, v["token"]) for s, v in toks.items() if v["net"] == "bsc" and s in ("BULLAUSDT", "RIVERUSDT", "AGTUSDT")]
    for u in urls["bsc"]:
        r = {}
        try:
            head = int(rpc(u, "eth_blockNumber", []), 16)
        except Exception as e:  # noqa: BLE001
            res[u] = {"err": str(e)[:120]}; print(u, res[u], flush=True); continue
        for s, tok in pick[:2]:
            for back in (0, 50_000, 200_000, 500_000, 1_000_000, 2_000_000, 4_000_000, 8_000_000):
                for span in (2000, 500):
                    try:
                        lg = rpc(u, "eth_getLogs", [{"address": tok, "topics": [TRANSFER], "fromBlock": hex(head - back - span), "toBlock": hex(head - back)}], 60)
                        r["%s back%d" % (s, back)] = len(lg); break
                    except Exception as e:  # noqa: BLE001
                        r["%s back%d" % (s, back)] = "ERR " + str(e)[:90]
                time.sleep(0.3)
        res[u] = r; print(u, r, flush=True)
    json.dump(res, open(OUT + "/_depth.json", "w"), indent=1)


if __name__ == "__main__":
    {"probe": probe, "run": run, "depth": depth}[sys.argv[1] if len(sys.argv) > 1 else "probe"]()
