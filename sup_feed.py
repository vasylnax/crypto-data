"""Ріст кількості монет в обігу за 90 діб для бота (фільтр LF, research/HYPOTHESES.md: DIL, 11.12.2026).
Історія: останні 130 діб із CoinGecko (bt-cg3, /tmp/cg3_hist.json.gz) + щоденне значення з /coins/markets (з ключем COINGECKO_KEY або без нього через безкоштовну адресу).
Вихід /tmp/sup → гілка bt-sup: sup90.json {updated, day, g: {монета: ріст за 90 діб}} і sup_hist.json.gz {монета: {доба: кількість}}."""
import gzip, json, os, time, urllib.parse, urllib.request

KEY = os.environ.get("COINGECKO_KEY", ""); OUT = "/tmp/sup"; os.makedirs(OUT, exist_ok=True)
BASE = "https://pro-api.coingecko.com/api/v3" if KEY else "https://api.coingecko.com/api/v3"


MAXS = {}                                                                  # максимальна (або загальна) емісія — для частки в обігу (лише журнал, LF2)


def markets(ids):
    out = {}
    for i in range(0, len(ids), 200):
        url = BASE + "/coins/markets?" + urllib.parse.urlencode({"vs_currency": "usd", "ids": ",".join(ids[i:i + 200]), "per_page": 250})
        for k in range(4):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=dict({"Accept": "application/json", "User-Agent": "crypto-data"}, **({"x-cg-pro-api-key": KEY} if KEY else {}))), timeout=60) as r:
                    for x in json.loads(r.read()):
                        if x.get("circulating_supply"):
                            out[x["id"]] = float(x["circulating_supply"]); MAXS[x["id"]] = x.get("max_supply") or x.get("total_supply")
                break
            except Exception as e:  # noqa: BLE001
                print("markets", type(e).__name__, str(e)[:80], flush=True); time.sleep(30 + 30 * k)
        time.sleep(1 if KEY else 15)
    return out


def growth(h, today, back=90):
    """Ріст від значення ~90 діб тому (найближча доба в межах 85–100) до останнього (не старшого за 5 діб)."""
    d = sorted((int(k), v) for k, v in h.items() if v and v > 0)
    if not d or today - d[-1][0] > 5:
        return None
    past = [v for k, v in d if today - 100 <= k <= today - 85]
    if not past:
        return None
    return d[-1][1] / past[-1] - 1


def main():
    H = json.load(gzip.open("/tmp/cg3_hist.json.gz", "rt")); today = int(time.time() // 86400)
    try:
        hist = json.load(gzip.open("/tmp/sup_hist.json.gz", "rt"))
    except Exception:  # noqa: BLE001
        hist = {}
    for s, v in H.items():                                                 # насіння: історія CoinGecko (капіталізація / ціна) за останні 130 діб
        if v.get("dead"):
            continue
        px = {int(p[0] // 86400000): p[1] for p in v.get("px") or [] if p[1]}; h = hist.setdefault(s, {})
        for p in v.get("mc") or []:
            d = int(p[0] // 86400000)
            if p[1] and d in px and d >= today - 130 and str(d) not in h:
                h[str(d)] = p[1] / px[d]
    ids = {s: v["id"] for s, v in H.items() if not v.get("dead") and not v.get("inactive")}; cur = markets(sorted(set(ids.values())))
    for s, i in ids.items():
        if i in cur:
            hist.setdefault(s, {})[str(today)] = cur[i]
    for s in list(hist):
        hist[s] = {k: v for k, v in hist[s].items() if int(k) >= today - 130}
    g = {}
    for s, h in hist.items():
        x = growth(h, today)
        if x is not None:
            g[s] = round(x, 4)
    json.dump({"updated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "t": int(time.time()), "day": today, "n": len(g), "fresh": sum(1 for s in ids if ids[s] in cur), "g": g,
               "fl": {s: round(cur[i] / MAXS[i], 4) for s, i in ids.items() if i in cur and MAXS.get(i)}}, open(OUT + "/sup90.json", "w"), separators=(",", ":"))
    with gzip.open(OUT + "/sup_hist.json.gz", "wt") as f:
        json.dump(hist, f, separators=(",", ":"))
    big = sorted(g.items(), key=lambda x: -x[1])[:12]; print("монет із ростом за 90 діб:", len(g), "| свіжих значень:", len(cur), "| >= 10.9%:", sum(1 for x in g.values() if x >= 0.109), "| найбільші:", big, flush=True)


if __name__ == "__main__":
    main()
