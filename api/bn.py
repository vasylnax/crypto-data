"""Vercel-функція (регіон Франкфурт): збирає публічні ф'ючерсні дані Binance по монеті.
GET /api/bn?k=<BN_KEY>&s=FF  -> JSON. Без ключа не працює."""
import json
import os
import urllib.request
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse

F = "https://fapi.binance.com"
UA = {"User-Agent": "Mozilla/5.0 crypto-data"}


def get(path):
    try:
        with urllib.request.urlopen(urllib.request.Request(F + path, headers=UA), timeout=12) as r:
            return json.loads(r.read().decode())
    except Exception as e:  # noqa: BLE001
        return {"error": str(e)[:120]}


def collect(sym):
    s = sym.upper() + "USDT"
    q = "?symbol=" + s
    out = {"symbol": s, "region": os.environ.get("VERCEL_REGION")}
    out["premium"] = get("/fapi/v1/premiumIndex" + q)
    out["funding_hist"] = get("/fapi/v1/fundingRate" + q + "&limit=30")
    out["klines_1h"] = get("/fapi/v1/klines" + q + "&interval=1h&limit=72")
    out["klines_5m"] = get("/fapi/v1/klines" + q + "&interval=5m&limit=96")
    for per, lim in (("5m", 96), ("1h", 72)):
        out["oi_" + per] = get("/futures/data/openInterestHist" + q + "&period=" + per + "&limit=" + str(lim))
        out["crowd_" + per] = get("/futures/data/globalLongShortAccountRatio" + q + "&period=" + per + "&limit=" + str(lim))
        out["top_acc_" + per] = get("/futures/data/topLongShortAccountRatio" + q + "&period=" + per + "&limit=" + str(lim))
        out["top_pos_" + per] = get("/futures/data/topLongShortPositionRatio" + q + "&period=" + per + "&limit=" + str(lim))
        out["taker_" + per] = get("/futures/data/takerlongshortRatio" + q + "&period=" + per + "&limit=" + str(lim))
    out["book"] = get("/fapi/v1/depth" + q + "&limit=500")
    return out


def scan():
    """Усі USDT-перпи одним запитом: ціна, зміна за добу, обсяг, фандинг + денні свічки за 91 день (хай, лой, закриття)."""
    from concurrent.futures import ThreadPoolExecutor
    tick = get("/fapi/v1/ticker/24hr")
    prem = get("/fapi/v1/premiumIndex")
    if not isinstance(tick, list) or not isinstance(prem, list):
        return {"error": "ticker/premium", "tick": tick if isinstance(tick, dict) else None}
    fund = {x["symbol"]: x.get("lastFundingRate") for x in prem}
    rows = {}
    for t in tick:
        sy = t["symbol"]
        if sy.endswith("USDT") and float(t.get("quoteVolume") or 0) > 3_000_000:
            rows[sy] = {"px": float(t["lastPrice"]), "chg24": float(t["priceChangePercent"]), "qv24": round(float(t["quoteVolume"])),
                        "fund": float(fund.get(sy) or 0)}
    def kl(sy):
        k = get("/fapi/v1/klines?symbol=" + sy + "&interval=1d&limit=91")
        return sy, [[float(x[2]), float(x[3]), float(x[4])] for x in k] if isinstance(k, list) else []
    with ThreadPoolExecutor(12) as ex:
        for sy, d in ex.map(kl, list(rows)):
            rows[sy]["d"] = d
    return rows


def lite(sym):
    """Легкий набір для перевірки сетапів: фандинг (історія), годинні свічки за 8 днів, OI і топи по годинах за 3 доби."""
    s = sym.upper() + "USDT"
    q = "?symbol=" + s
    return {"premium": get("/fapi/v1/premiumIndex" + q), "funding_hist": get("/fapi/v1/fundingRate" + q + "&limit=30"),
            "klines_1h": get("/fapi/v1/klines" + q + "&interval=1h&limit=192"),
            "oi_1h": get("/futures/data/openInterestHist" + q + "&period=1h&limit=72"),
            "top_pos_1h": get("/futures/data/topLongShortPositionRatio" + q + "&period=1h&limit=72"),
            "crowd_1h": get("/futures/data/globalLongShortAccountRatio" + q + "&period=1h&limit=72")}


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        qs = parse_qs(urlparse(self.path).query)
        key = os.environ.get("BN_KEY")
        if not key or qs.get("k", [""])[0] != key:
            self.send_response(403); self.end_headers(); self.wfile.write(b"forbidden"); return
        if qs.get("scan"):
            body = json.dumps(scan()).encode()
        elif qs.get("lite"):
            from concurrent.futures import ThreadPoolExecutor
            ls = [x for x in qs.get("lite", [""])[0].split(",") if x][:12]
            with ThreadPoolExecutor(6) as ex:
                body = json.dumps(dict(zip(ls, ex.map(lite, ls)))).encode()
        else:
            syms = [x for x in qs.get("s", [""])[0].split(",") if x][:5]
            body = json.dumps({x: collect(x) for x in syms}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)
