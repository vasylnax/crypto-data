"""CZ (research/HYPOTHESES.md 12.12.2026): денна історія OI і ліквідацій на всіх біржах (Coinalyze). Ключ — лише із секрету COINALYZE_KEY.
Вихід /tmp/cz/cz.json.gz: {"ex": {код: назва}, "d0": перший день (unix/86400), "oi": {SYM: {код біржі: [..по днях..]}}, "lq": {SYM: {код: [[лонги, шорти], ..]}}}"""
import gzip, json, os, time, urllib.request, urllib.error, urllib.parse

K = os.environ.get("COINALYZE_KEY", ""); B = "https://api.coinalyze.net/v1/"; OUT = "/tmp/cz"; os.makedirs(OUT, exist_ok=True); T0 = time.time()
D0 = 19662; D1 = int(time.time()) // 86400 - 1; N = D1 - D0 + 1                       # 01.11.2023 … учора


def get(path, **p):
    url = B + path + ("?" + urllib.parse.urlencode(p) if p else "")
    for i in range(6):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"api_key": K, "User-Agent": "crypto-data"}), timeout=60) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            if e.code == 429:
                time.sleep(float(e.headers.get("Retry-After") or 5) + 1); continue
            if e.code in (400, 404):
                return None
            time.sleep(3 + 3 * i)
        except Exception:  # noqa: BLE001
            time.sleep(3 + 3 * i)
    return None


def base(sym):
    b = sym[:-4]
    for pre, mul in (("1000000", 1e6), ("1000", 1e3), ("1M", 1e6)):
        if b.startswith(pre) and len(b) > len(pre):
            return b[len(pre):]
    return b


def main():
    print("secret:", "set" if K else "EMPTY"); ex = {x["code"]: x["name"] for x in get("exchanges") or []}; mk = get("future-markets") or []
    want = {}
    for s in json.load(open("research/replay/all_syms.json")):
        want.setdefault(base(s), s)
    M = [m for m in mk if m.get("is_perpetual") and m.get("base_asset") in want and m.get("quote_asset") in ("USDT", "USD", "USDC")]
    print("бірж %d, ринків усього %d, наших безстрокових %d, монет %d" % (len(ex), len(mk), len(M), len({m["base_asset"] for m in M})), flush=True)
    sy = [m["symbol"] for m in M]; info = {m["symbol"]: (want[m["base_asset"]], m["exchange"]) for m in M}; oi = {}; lq = {}; bad = 0
    for kind, path, store in (("oi", "open-interest-history", oi), ("lq", "liquidation-history", lq)):
        for i in range(0, len(sy), 20):
            if time.time() - T0 > 19000:
                print("НЕ ВСТИГЛИ:", kind, i, len(sy)); break
            t = time.time(); d = get(path, symbols=",".join(sy[i:i + 20]), interval="daily", **{"from": D0 * 86400, "to": (D1 + 1) * 86400 - 1, "convert_to_usd": "true"})
            if d is None:
                bad += 1
            for x in d or []:
                s, e = info[x["symbol"]]; h = x.get("history") or []
                if not h:
                    continue
                if kind == "oi":
                    a = [None] * N
                    for r in h:
                        j = int(r["t"]) // 86400 - D0
                        if 0 <= j < N:
                            a[j] = round(float(r["c"]))
                else:
                    a = [None] * N
                    for r in h:
                        j = int(r["t"]) // 86400 - D0
                        if 0 <= j < N:
                            a[j] = [round(float(r.get("l") or 0)), round(float(r.get("s") or 0))]
                store.setdefault(s, {})[e] = a
            if i % 400 == 0:
                print(kind, i, len(sy), "монет", len(store), "помилок", bad, round(time.time() - T0), "с", flush=True)
            time.sleep(max(0.0, 31.0 - (time.time() - t)))                                # 20 символів = 20 викликів; ліміт 40 за хвилину
    json.dump({"ex": ex, "d0": D0, "n": N, "oi": oi, "lq": lq}, gzip.open(OUT + "/cz.json.gz", "wt")); print("готово: OI монет %d, ліквідації монет %d, %d с" % (len(oi), len(lq), time.time() - T0))


if __name__ == "__main__":
    main()
