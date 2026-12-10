"""Знімок позицій прибуткових гаманців Hyperliquid (раз на годину, GitHub Actions) → гілка hl-wallets, файл snap/РРРР-ММ-ДД/ГГ.json.gz.
Відбір (фіксований 09.12.2026): прибуток за весь час >= $1 млн, за місяць > 0, рахунок >= $100 тис., оборот/прибуток < 2000 (без маркетмейкерів); до 500 гаманців за прибутком."""
import gzip, json, os, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

OUT = sys.argv[1] if len(sys.argv) > 1 else "/tmp/hl"


def get(u, t=180):
    with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 crypto-data"}), timeout=t) as r:
        return json.loads(r.read())


def post(body, tries=4):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request("https://api.hyperliquid.xyz/info", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}), timeout=30) as r:
                return json.loads(r.read())
        except Exception:  # noqa: BLE001
            time.sleep(1.5 + 2 * i)
    return None


def pick(rows):
    out = []
    for r in rows:
        try:
            w = dict(r["windowPerformances"]); a, m = float(w["allTime"]["pnl"]), float(w["month"]["pnl"]); v = float(w["allTime"]["vlm"]); acct = float(r["accountValue"])
        except Exception:  # noqa: BLE001
            continue
        if a >= 1e6 and m > 0 and acct >= 1e5 and v / a < 2000:
            out.append({"a": r["ethAddress"], "pnl": round(a), "pnl_m": round(m), "pnl_w": round(float(w["week"]["pnl"])), "acct": round(acct), "vlm": round(v)})
    return sorted(out, key=lambda x: -x["pnl"])[:500]


def state(w):
    j = post({"type": "clearinghouseState", "user": w["a"]})
    if not j:
        return None
    pos = []
    for p in j.get("assetPositions", []):
        q = p.get("position", {})
        try:
            sz = float(q["szi"]); pos.append([q["coin"], round(float(q["positionValue"]) * (1 if sz > 0 else -1)), float(q.get("entryPx") or 0), round(float(q.get("unrealizedPnl") or 0))])
        except Exception:  # noqa: BLE001
            continue
    return {"a": w["a"], "acct": round(float(j.get("marginSummary", {}).get("accountValue", 0))), "pos": pos}


LB = "https://stats-data.hyperliquid.xyz/Mainnet/leaderboard"


def wallets():
    """Відбір гаманців за рейтингом (важкий запит ~20 МБ — не частіше ніж кілька разів на добу)."""
    return pick(get(LB).get("leaderboardRows", []))


def snap(out, W, t=None):
    """Знімок позицій гаманців W → out/snap/РРРР-ММ-ДД/ГГ.json.gz. Повертає (шлях, стани, ціни)."""
    t = t or int(time.time())
    with ThreadPoolExecutor(6) as ex:
        S = [s for s in ex.map(state, W) if s]
    ctx = post({"type": "metaAndAssetCtxs"}) or [{}, []]
    px = {u["name"]: [float(c.get("markPx") or 0), float(c.get("openInterest") or 0), float(c.get("funding") or 0)] for u, c in zip(ctx[0].get("universe", []), ctx[1])}
    d = os.path.join(out, "snap", time.strftime("%Y-%m-%d", time.gmtime(t))); os.makedirs(d, exist_ok=True); path = os.path.join(d, time.strftime("%H", time.gmtime(t)) + ".json.gz")
    with gzip.open(path, "wt") as f:
        json.dump({"t": t, "wallets": W, "states": S, "px": px}, f, separators=(",", ":"))
    return path, S, px


def net(S):
    n = {}
    for s in S:
        for coin, usd, _, _ in s["pos"]:
            x = n.setdefault(coin, [0, 0, 0, 0]); x[0 if usd > 0 else 1] += abs(usd); x[2 if usd > 0 else 3] += 1
    return n


if __name__ == "__main__":
    W = wallets(); path, S, px = snap(OUT, W)
    with open(os.path.join(OUT, "wallets.json"), "w") as f:
        json.dump({"t": int(time.time()), "wallets": W}, f)
    top = sorted(net(S).items(), key=lambda kv: -(kv[1][0] + kv[1][1]))[:14]
    print("гаманців відібрано %d, зі станом %d, монет із позиціями %d" % (len(W), len(S), len(net(S))))
    for c, (lu, su, ln, sn) in top:
        print("  %-8s лонг $%.1f млн (%d гаманців) | шорт $%.1f млн (%d)" % (c, lu / 1e6, ln, su / 1e6, sn))
