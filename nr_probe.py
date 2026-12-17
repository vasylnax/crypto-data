"""Проба запасного шляху для BNB Chain: скільки переказів у кожної монети плану (оцінка за вибіркою вікон), щоб вирішити,
чи можна відновити власників з журналу переказів через звичайний вузол NodeReal (eth_getLogs, 50 CU за запит, вікно < 50,000 блоків).
Друкує лише розміри, оцінки й помилки (без ключа). Результат — /tmp/nr/probe.json."""
import bisect, calendar, json, os, time, urllib.error, urllib.request

KEY = (os.environ.get("NODEREAL_KEY") or "").strip()
if "/" in KEY:
    KEY = [p for p in KEY.rstrip("/").split("/") if p][-1]
URL = "https://bsc-mainnet.nodereal.io/v1/" + KEY
TR = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
T_LAST = [0.0]; N_CALL = [0]


def call(method, params, timeout=120):
    for k in range(5):
        time.sleep(max(0.0, 0.4 - (time.time() - T_LAST[0]))); T_LAST[0] = time.time(); N_CALL[0] += 1
        try:
            req = urllib.request.Request(URL, json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode(), {"Content-Type": "application/json", "User-Agent": "Mozilla/5.0 crypto-data"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read()
            d = json.loads(raw)
            if d.get("error"):
                e = str(d["error"])[:160]
                if "-32005" in e or "limit" in e.lower():
                    time.sleep(3 + 3 * k); continue
                return None, e, len(raw)
            return d.get("result"), "", len(raw)
        except urllib.error.HTTPError as e:
            b = e.read()[:160].decode("utf-8", "replace")
            if e.code == 429:
                time.sleep(3 + 3 * k); continue
            return None, "HTTP %d %s" % (e.code, b), 0
        except Exception as e:  # noqa: BLE001
            last = repr(e)[:140].replace(KEY, "***"); time.sleep(2)
    return None, "не вдалося: " + (locals().get("last") or "429"), 0


if __name__ == "__main__":
    G = [g for g in json.load(open("research/replay/gr_tokens.json")) if g["chain"] == "bsc-mainnet"]
    head = int(call("eth_blockNumber", [])[0], 16)
    # таблиця «блок → час» з кроком 2 млн блоків
    bs = list(range(30_000_000, head, 2_000_000)) + [head]; ts = []
    for b in bs:
        r, e, _ = call("eth_getBlockByNumber", [hex(b), False]); ts.append(int(r["timestamp"], 16))
    print("голова", head, "; блок 30 млн:", time.strftime("%Y-%m-%d", time.gmtime(ts[0])), "; блоків за останню добу ≈", int(86400 * 2_000_000 / max(1, ts[-2] - ts[-3])))

    def blk(day):
        t = calendar.timegm(time.strptime(day, "%Y-%m-%d")); i = bisect.bisect_left(ts, t)
        if i <= 0:
            return bs[0]
        if i >= len(ts):
            return head
        return int(bs[i - 1] + (bs[i] - bs[i - 1]) * (t - ts[i - 1]) / max(1, ts[i] - ts[i - 1]))

    # 1) межа вікна і список адрес в одному запиті
    a3 = [g["addr"] for g in G[:3]]
    for span in (49_999, 49_000, 20_000):
        r, e, n = call("eth_getLogs", [{"address": a3, "topics": [TR], "fromBlock": hex(head - 3_000_000 - span), "toBlock": hex(head - 3_000_000)}])
        print("вікно %d, три адреси: %s, %d байт" % (span, ("журналів %d" % len(r)) if r is not None else "ПОМИЛКА " + e, n))
    # 2) оцінка кількості переказів на монету: 14 вікон по 5,000 блоків рівномірно від появи ф'ючерса мінус 60 днів до голови
    out = {}; tot = 0
    for g in G:
        b0 = blk(g["d0"]) - 2_500_000; b0 = max(bs[0], b0); K = 14; W = 5_000; cnt = []; byt = 0; err = ""
        for k in range(K):
            f = int(b0 + (head - W - b0) * k / (K - 1))
            r, e, n = call("eth_getLogs", [{"address": g["addr"], "topics": [TR], "fromBlock": hex(f), "toBlock": hex(f + W - 1)}])
            if r is None:
                err = e; cnt.append(None)
            else:
                cnt.append(len(r)); byt += n
        ok = [c for c in cnt if c is not None]
        est = int(sum(ok) / max(1, len(ok)) / W * (head - b0)) if ok else -1
        out[g["s"]] = {"b0": b0, "est": est, "cnt": cnt, "err": err}; tot += max(0, est)
        print("%-18s з %s: блоків %5.1f млн, оцінка переказів %10s, у вікнах %s %s" % (g["s"], g["d0"], (head - b0) / 1e6, format(est, ","), cnt, err[:80]), flush=True)
    es = sorted((v["est"], s) for s, v in out.items())
    print("разом за оцінкою %s переказів; без 10 найбільших %s; найбільші: %s" % (format(tot, ","), format(sum(e for e, _ in es[:-10]), ","), [(s, e) for e, s in es[-10:]]))
    print("запитів", N_CALL[0])
    os.makedirs("/tmp/nr", exist_ok=True); json.dump({"head": head, "bs": bs, "ts": ts, "tok": out}, open("/tmp/nr/probe.json", "w"))
