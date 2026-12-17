"""Проба запасного шляху для BNB Chain: чи можна читати перекази токена (eth_getLogs) через звичайний вузол NodeReal з нашим ключем.
Друкує лише розміри відповідей, час і помилки (без ключа)."""
import json, os, time, urllib.error, urllib.request

KEY = (os.environ.get("NODEREAL_KEY") or "").strip()
if "/" in KEY:
    KEY = [p for p in KEY.rstrip("/").split("/") if p][-1]
URL = "https://bsc-mainnet.nodereal.io/v1/" + KEY
TR = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"


def call(method, params, timeout=90):
    t = time.time()
    try:
        req = urllib.request.Request(URL, json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode(), {"Content-Type": "application/json", "User-Agent": "Mozilla/5.0 crypto-data"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
        d = json.loads(raw); return d.get("result"), (str(d.get("error"))[:160] if d.get("error") else ""), time.time() - t, len(raw)
    except urllib.error.HTTPError as e:
        return None, "HTTP %d %s" % (e.code, e.read()[:160].decode("utf-8", "replace")), time.time() - t, 0
    except Exception as e:  # noqa: BLE001
        return None, repr(e)[:140].replace(KEY, "***"), time.time() - t, 0


if __name__ == "__main__":
    G = {g["s"]: g for g in json.load(open("research/replay/gr_tokens.json")) if g["chain"] == "bsc-mainnet"}
    head, err, _, _ = call("eth_blockNumber", []); print("голова:", int(head, 16) if head else err); head = int(head, 16)
    for sym in ("LYNUSDT", "ACEUSDT", "CAKEUSDT"):
        if sym not in G:
            continue
        tok = G[sym]["addr"]; print("==", sym, "з", G[sym]["d0"])
        for back in (200_000, 5_000_000, 30_000_000, 70_000_000):
            for span in (50_000, 10_000, 2_000, 500):
                res, err, dt, n = call("eth_getLogs", [{"address": tok, "topics": [TR], "fromBlock": hex(head - back - span), "toBlock": hex(head - back)}])
                print("  глибина %9d, вікно %6d: %s, %.1f с, %d байт" % (back, span, ("журналів %d" % len(res)) if res is not None else ("ПОМИЛКА " + err), dt, n), flush=True)
                time.sleep(0.4)
                if res is not None:
                    break
        res, err, dt, n = call("nr_getTokenHolderCount", [tok]); print("  власників зараз:", int(res, 16) if isinstance(res, str) else err)
        res, err, dt, n = call("eth_call", [{"to": tok, "data": "0x18160ddd"}, hex(head - 30_000_000)]); print("  емісія на глибині 30 млн блоків (архів):", ("є, %d байт" % n) if res else err)
