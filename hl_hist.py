"""Hyperliquid: криві прибутку випадкових активних гаманців (portfolio → perpAllTime) для перевірки, чи минулий прибуток передбачає майбутній. Вихід /tmp/hlh/hist.json.gz (гілка hl-hist)."""
import gzip, json, os, random, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor

OUT = "/tmp/hlh"; os.makedirs(OUT, exist_ok=True); N = int(os.environ.get("HL_N") or 3000)


def post(body):
    for i in range(7):
        try:
            with urllib.request.urlopen(urllib.request.Request("https://api.hyperliquid.xyz/info", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}), timeout=30) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            time.sleep((8 if e.code == 429 else 2) * (i + 1))
        except Exception:  # noqa: BLE001
            time.sleep(2 + 2 * i)
    return None


def one(r):
    time.sleep(0.35); j = post({"type": "portfolio", "user": r["a"]})
    if not j:
        return None
    p = dict(j).get("perpAllTime", {})
    return dict(r, pnl_h=[[int(t), round(float(v))] for t, v in p.get("pnlHistory", [])], acct_h=[[int(t), round(float(v))] for t, v in p.get("accountValueHistory", [])])


if __name__ == "__main__":
    with urllib.request.urlopen(urllib.request.Request("https://stats-data.hyperliquid.xyz/Mainnet/leaderboard", headers={"User-Agent": "Mozilla/5.0 crypto-data"}), timeout=180) as r:
        rows = json.loads(r.read())["leaderboardRows"]
    C = []
    for r in rows:
        w = dict(r["windowPerformances"]); v = float(w["allTime"]["vlm"])
        if v >= 5e7:
            C.append({"a": r["ethAddress"], "pnl": round(float(w["allTime"]["pnl"])), "vlm": round(v), "acct": round(float(r["accountValue"]))})
    random.Random(20261209).shuffle(C); S = C[:N]; print("гаманців у рейтингу", len(rows), "з оборотом >= $50 млн", len(C), "беру", len(S), flush=True)
    out = []; t0 = time.time()
    with ThreadPoolExecutor(3) as ex:
        for k, x in enumerate(ex.map(one, S)):
            if x:
                out.append(x)
            if k % 250 == 0:
                print(k, len(out), round(time.time() - t0), flush=True)
    with gzip.open(OUT + "/hist.json.gz", "wt") as f:
        json.dump({"t": int(time.time()), "candidates": len(C), "wallets": out}, f, separators=(",", ":"))
    print("готово", len(out), round(time.time() - t0))
