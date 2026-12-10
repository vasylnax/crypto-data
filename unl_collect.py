"""UNL: графіки розблокувань токенів з відкритого набору DefiLlama (emissions). Пише <OUT>/probe.txt, <OUT>/list.json і <OUT>/e/<protocol>.json."""
import json, os, time, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

OUT = os.environ.get("UNL_OUT", "/tmp/unl")
UA = {"User-Agent": "Mozilla/5.0 crypto-data"}
LISTS = ["https://defillama-datasets.llama.fi/emissions", "https://defillama-datasets.llama.fi/emissionsIndex",
         "https://defillama-datasets.llama.fi/emissionsProtocolsList", "https://api.llama.fi/emissions"]
DETAIL = ["https://defillama-datasets.llama.fi/emissions/{p}", "https://defillama-datasets.llama.fi/emission/{p}", "https://api.llama.fi/emission/{p}"]


def get(url, tries=3):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            if e.code in (400, 401, 402, 403, 404):
                return e.code, b""
            time.sleep(3 + 3 * i)
        except Exception as e:  # noqa: BLE001
            err = str(e)[:80]; time.sleep(3 + 3 * i)
    return 0, b""


def main():
    os.makedirs(os.path.join(OUT, "e"), exist_ok=True); probe = []
    L = None
    for u in LISTS:
        code, raw = get(u); probe.append("%s %s %d" % (u, code, len(raw)))
        if raw and L is None:
            try:
                j = json.loads(raw)
                if isinstance(j, dict):
                    j = j.get("protocols") or j.get("data") or list(j.values())
                if isinstance(j, list) and len(j) > 10:
                    L = j; open(os.path.join(OUT, "list.json"), "wb").write(raw); probe.append("  -> список, записів %d, приклад: %s" % (len(j), json.dumps(j[0])[:400]))
            except Exception as e:  # noqa: BLE001
                probe.append("  -> не JSON: %s" % raw[:200])
    for p in ("arbitrum", "aptos", "sui"):
        for d in DETAIL:
            u = d.format(p=p); code, raw = get(u); probe.append("%s %s %d %s" % (u, code, len(raw), raw[:300]))
    open(os.path.join(OUT, "probe.txt"), "w").write("\n".join(probe)); print("\n".join(probe))
    if not L:
        return
    ok_tpl = None
    for d in DETAIL:
        c, r = get(d.format(p="arbitrum"))
        if r and len(r) > 200:
            ok_tpl = d; break
    if not ok_tpl:
        print("графіків окремих протоколів немає"); return

    def slug(x):
        if isinstance(x, str):
            return x
        return x.get("name") or x.get("protocolId") or x.get("token") or ""

    def one(x):
        s = slug(x)
        if not s:
            return 0
        for c in (s, s.lower().replace(" ", "-")):
            code, r = get(ok_tpl.format(p=urllib.parse.quote(str(c))))
            if r and len(r) > 200:
                open(os.path.join(OUT, "e", str(c).replace("/", "_") + ".json"), "wb").write(r); return 1
        return 0

    import urllib.parse  # noqa: E402
    with ThreadPoolExecutor(6) as ex:
        n = sum(ex.map(one, L))
    print("завантажено графіків:", n)


if __name__ == "__main__":
    main()
