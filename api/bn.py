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


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        qs = parse_qs(urlparse(self.path).query)
        key = os.environ.get("BN_KEY")
        if not key or qs.get("k", [""])[0] != key:
            self.send_response(403); self.end_headers(); self.wfile.write(b"forbidden"); return
        syms = [x for x in qs.get("s", [""])[0].split(",") if x][:5]
        body = json.dumps({x: collect(x) for x in syms}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)
