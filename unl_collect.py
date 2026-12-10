"""UNL: графіки розблокувань токенів з відкритого набору DefiLlama (emissions). Пише <OUT>/list.json і <OUT>/e/<protocol>.json."""
import json, os, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor

OUT = os.environ.get("UNL_OUT", "/tmp/unl")
UA = {"User-Agent": "Mozilla/5.0 crypto-data"}
BASES = ["https://api.llama.fi", "https://defillama-datasets.llama.fi"]


def get(url, tries=4):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (400, 404):
                return None
            time.sleep(3 + 3 * i)
        except Exception:  # noqa: BLE001
            time.sleep(3 + 3 * i)
    return None


def main():
    os.makedirs(os.path.join(OUT, "e"), exist_ok=True)
    raw = get(BASES[0] + "/emissions")
    if not raw:
        print("список недоступний"); return
    open(os.path.join(OUT, "list.json"), "wb").write(raw)
    L = json.loads(raw); print("протоколів у списку:", len(L))
    names = [x.get("token") or x.get("name") for x in L]
    slugs = []
    for x in L:
        s = x.get("protocolId") or x.get("name") or ""
        slugs.append(s)
    print("приклад запису:", json.dumps(L[0])[:600])

    def one(x):
        cands = [x.get("name"), x.get("protocolId"), (x.get("name") or "").lower().replace(" ", "-")]
        for c in cands:
            if not c:
                continue
            r = get(BASES[0] + "/emission/" + str(c))
            if r and len(r) > 50:
                fn = os.path.join(OUT, "e", str(c).replace("/", "_") + ".json")
                open(fn, "wb").write(r); return 1
        return 0

    with ThreadPoolExecutor(6) as ex:
        n = sum(ex.map(one, L))
    print("завантажено графіків:", n)


if __name__ == "__main__":
    main()
