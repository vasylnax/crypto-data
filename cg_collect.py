"""Історична капіталізація з CoinGecko (365 днів, щодня) для монет Binance-ф'ючерсів (research/replay/cg_targets.json).
Перевірка, що це та сама монета: ціна CoinGecko × множник проти добових закриттів Binance. Вихід: /tmp/cgh/cg_hist.json.gz, гілка bt-cg (з проміжними збереженнями)."""
import gzip, json, math, os, subprocess, time, urllib.error, urllib.request

OUT = "/tmp/cgh"; os.makedirs(OUT, exist_ok=True)
UA = {"User-Agent": "Mozilla/5.0 crypto-data", "Accept": "application/json"}
LOG = {"req": 0, "429": 0, "fail": 0}


def get(u):
    for k in range(6):
        time.sleep(7.5)
        LOG["req"] += 1
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=40) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code == 429:
                LOG["429"] += 1; time.sleep(60 + 30 * k); continue
            if e.code in (400, 404):
                return None
            time.sleep(10)
        except Exception:  # noqa: BLE001
            time.sleep(10)
    LOG["fail"] += 1
    return None


def push(res, final=False):
    with gzip.open(OUT + "/cg_hist.json.gz", "wt") as f:
        json.dump(res, f, separators=(",", ":"))
    json.dump(dict(LOG, done=len(res), final=final), open(OUT + "/_log.json", "w"))
    tok = os.environ.get("GH_TOKEN"); repo = os.environ.get("GITHUB_REPOSITORY")
    if not tok or not repo:
        return
    br = os.environ.get("CG_BRANCH", "bt-cg")
    cmds = [["git", "init", "-q", "-b", br], ["git", "config", "user.name", "crypto-data-bot"], ["git", "config", "user.email", "actions@users.noreply.github.com"],
            ["git", "add", "-A"], ["git", "commit", "-q", "-m", "cg %d" % len(res)], ["git", "push", "-q", "-f", "https://x-access-token:%s@github.com/%s.git" % (tok, repo), br]]
    for c in cmds:
        subprocess.run(c, cwd=OUT, capture_output=True)


def match(chart, mult, daily):
    px = {time.strftime("%Y-%m-%d", time.gmtime(p[0] / 1000)): p[1] for p in chart.get("prices") or [] if p[1]}
    common = sorted(set(px) & set(daily))
    if len(common) < 20:
        return None
    r = sorted(px[d] * mult / daily[d] for d in common)
    med = r[len(r) // 2]
    return med if abs(math.log(med)) < math.log(1.1) else None


def main():
    T = json.load(open("research/replay/cg_targets.json"))
    if os.environ.get("CG_ONLY") == "noid":                                # окремий прогін: лише монети, яких немає в топ-4000 (мертві/малі)
        T = [t for t in T if not t["ids"]]
    allc = get("https://api.coingecko.com/api/v3/coins/list") or []
    bysym = {}
    for c in allc:
        bysym.setdefault((c.get("symbol") or "").lower(), []).append(c["id"])
    res = {}
    for n, t in enumerate(T):
        ids = t["ids"] or bysym.get(t["base"], [])[:3]
        for cid in ids:
            ch = get("https://api.coingecko.com/api/v3/coins/%s/market_chart?vs_currency=usd&days=365&interval=daily" % cid)
            if not ch:
                continue
            med = match(ch, t["mult"], t["daily"])
            if med is None:
                continue
            res[t["s"]] = {"id": cid, "ratio": med, "mult": t["mult"], "px": ch.get("prices"), "mc": ch.get("market_caps")}
            break
        if n % 40 == 39:
            push(res); print(n + 1, "of", len(T), "found", len(res), LOG, flush=True)
    push(res, final=True); print("done", len(res), LOG, flush=True)


if __name__ == "__main__":
    main()
