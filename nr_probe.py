"""Проба 4: яка монета частини дає аномально багато переказів (щільність переказів на блок у кількох місцях історії). Без ключа в друку."""
import json, os, sys, time, urllib.error, urllib.request

KEY = (os.environ.get("NODEREAL_KEY") or "").strip()
if "/" in KEY:
    KEY = [p for p in KEY.rstrip("/").split("/") if p][-1]
URL = "https://bsc-mainnet.nodereal.io/v1/" + KEY
TR = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"


def once(method, params, timeout=60):
    try:
        req = urllib.request.Request(URL, json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode(), {"Content-Type": "application/json", "User-Agent": "Mozilla/5.0 crypto-data"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            d = json.loads(r.read())
        return (d.get("result"), "") if not d.get("error") else (None, str(d["error"])[:90])
    except Exception as e:  # noqa: BLE001
        return None, repr(e)[:90].replace(KEY, "***")


if __name__ == "__main__":
    SH = json.load(open("research/replay/nr_shards.json")); E = json.load(open("research/replay/nr_est.json"))
    G = {g["s"]: g for g in json.load(open("research/replay/gr_tokens.json")) if g["chain"] == "bsc-mainnet"}
    ks = [int(x) for x in (os.environ.get("NR_LIMIT") or "2").split(",")]; W = 60
    PTS = [52_000_000, 52_860_000, 56_000_000, 62_000_000, 70_000_000, 80_000_000, 90_000_000, 100_000_000, 110_000_000, 120_000_000, 130_000_000, 137_000_000]
    for k in ks:
        print("== частина", k)
        for s in SH["shards"][k]:
            row = []
            for b in PTS:
                if b < E[s]["dep"]:
                    row.append("-"); continue
                r, e = once("eth_getLogs", [{"address": G[s]["addr"], "topics": [TR], "fromBlock": hex(b), "toBlock": hex(b + W - 1)}]); time.sleep(0.5)
                row.append(round(len(r) / W, 1) if r is not None else "!" + e[:28])
            print("DENS %-16s %s" % (s, row), flush=True)
