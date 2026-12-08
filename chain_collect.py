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


if __name__ == "__main__":
    {"probe": probe}[sys.argv[1] if len(sys.argv) > 1 else "probe"]()
