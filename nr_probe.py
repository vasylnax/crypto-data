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


def call(method, params, timeout=120, gap=0.4):
    for k in range(5):
        time.sleep(max(0.0, gap - (time.time() - T_LAST[0]))); T_LAST[0] = time.time(); N_CALL[0] += 1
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


def table(head, step=200_000):
    bs = list(range(step, head, step)) + [head]; ts = []
    for b in bs:
        r, e, _ = call("eth_getBlockByNumber", [hex(b), False], gap=0.13); ts.append(int(r["timestamp"], 16))
    return bs, ts


if __name__ == "__main__":
    # Проба 2: таблиця «блок → час», блок появи контракту кожної монети, оцінка переказів ДО появи ф'ючерса (після — вже є з проби 1).
    G = [g for g in json.load(open("research/replay/gr_tokens.json")) if g["chain"] == "bsc-mainnet"]
    head = int(call("eth_blockNumber", [])[0], 16); bs, ts = table(head)
    print("голова", head, "точок таблиці", len(bs))
    for i in range(0, len(bs), 60):
        print("TBL " + json.dumps([bs[i:i + 60], ts[i:i + 60]], separators=(",", ":")))

    def blk(day):
        t = calendar.timegm(time.strptime(day, "%Y-%m-%d")); i = bisect.bisect_left(ts, t)
        if i <= 0:
            return bs[0]
        if i >= len(ts):
            return head
        return int(bs[i - 1] + (bs[i] - bs[i - 1]) * (t - ts[i - 1]) / max(1, ts[i] - ts[i - 1]))

    out = {}
    for g in G:
        lo, hi = 1, head                                   # найменший блок, де в адреси вже є код (з точністю 4,000 блоків)
        r, e, _ = call("eth_getCode", [g["addr"], hex(head)], gap=0.15)
        if not r or r == "0x":
            print("EST " + json.dumps({"s": g["s"], "err": "немає коду: " + str(e)[:80]})); continue
        while hi - lo > 4_000:
            m = (lo + hi) // 2; r, e, _ = call("eth_getCode", [g["addr"], hex(m)], gap=0.15)
            if r is None:
                print(g["s"], "getCode:", e[:100]); break
            if r != "0x":
                hi = m
            else:
                lo = m + 1
        dep = lo; b0 = max(dep, blk(g["d0"]) - 2_500_000)   # b0 — звідки рахувала проба 1
        cnt = []
        if b0 - dep > 400_000:                             # є довга історія до ф'ючерса — оцінюємо її окремо, 10 вікон по 5,000 блоків
            K = 10; W = 5_000
            for k in range(K):
                f = int(dep + (b0 - W - dep) * k / (K - 1)); r, e, n = call("eth_getLogs", [{"address": g["addr"], "topics": [TR], "fromBlock": hex(f), "toBlock": hex(f + W - 1)}])
                cnt.append(len(r) if r is not None else None)
        ok = [c for c in cnt if c is not None]; pre = int(sum(ok) / max(1, len(ok)) / 5_000 * (b0 - dep)) if ok else 0
        out[g["s"]] = {"s": g["s"], "dep": dep, "b0": b0, "pre": pre, "cnt": cnt}
        print("EST " + json.dumps(out[g["s"]], separators=(",", ":")), flush=True)
    print("запитів", N_CALL[0])
