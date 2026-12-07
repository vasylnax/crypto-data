#!/usr/bin/env python3
"""Збирає ринкові дані з публічних API бірж і зберігає їх у data/.

Без ключів API. Тільки стандартна бібліотека Python.
- data/status.json   — які джерела доступні з сервера GitHub
- data/market.json   — усі ф'ючерси Binance: ціна, зміна 24h, обсяг, фандинг
- data/watch/<SYM>.json — детально по монетах зі watchlist.txt:
    OI, L/S натовпу, L/S топів (рахунки й позиції), taker buy/sell,
    спот і ф'ючерсний чистий приплив (як на Coinglass) по 5m свічках
- data/funding_scan.json — накопичений фандинг 7д/30д (раз на 6 годин)
"""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
WATCH_DIR = os.path.join(DATA, "watch")
UA = {"User-Agent": "crypto-data-collector/1.0"}

FAPI = "https://fapi.binance.com"
SAPI = "https://api.binance.com"

PROBES = {
    "binance_futures": FAPI + "/fapi/v1/ping",
    "binance_spot": SAPI + "/api/v3/ping",
    "binance_spot_vision": "https://data-api.binance.vision/api/v3/ping",
    "bybit": "https://api.bybit.com/v5/market/time",
    "okx": "https://www.okx.com/api/v5/public/time",
    "hyperliquid": "https://api.hyperliquid.xyz/info",
}


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def get(url, timeout=20, post=None):
    data = json.dumps(post).encode() if post is not None else None
    headers = dict(UA)
    if post is not None:
        headers["Content-Type"] = "application/json"
    url = urllib.parse.quote(url, safe=":/?&=%-_.~,")
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def safe(url, **kw):
    try:
        return get(url, **kw), None
    except urllib.error.HTTPError as e:
        return None, f"HTTP {e.code}"
    except Exception as e:  # noqa: BLE001
        return None, type(e).__name__ + ": " + str(e)[:120]


def write(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))


def probe():
    out = {}
    for name, url in PROBES.items():
        post = {"type": "meta"} if name == "hyperliquid" else None
        _, err = safe(url, post=post, timeout=10)
        out[name] = "ok" if err is None else err
    return out


def market():
    prem, e1 = safe(FAPI + "/fapi/v1/premiumIndex")
    tick, e2 = safe(FAPI + "/fapi/v1/ticker/24hr")
    if prem is None or tick is None:
        return None, e1 or e2
    t = {x["symbol"]: x for x in tick}
    rows = []
    for p in prem:
        s = p["symbol"]
        if not s.endswith("USDT") or s not in t:
            continue
        x = t[s]
        rows.append({
            "s": s,
            "price": float(x["lastPrice"]),
            "chg24": float(x["priceChangePercent"]),
            "qvol24": round(float(x["quoteVolume"])),
            "funding": round(float(p["lastFundingRate"]) * 100, 4),
            "next_funding": p.get("nextFundingTime"),
        })
    rows.sort(key=lambda r: r["funding"])
    return {"updated": now_iso(), "count": len(rows), "rows": rows}, None


def netflow_from_klines(kl):
    """Чистий приплив = taker buy quote - taker sell quote (як Coinglass)."""
    out = []
    for k in kl:
        qv = float(k[7])
        tb = float(k[10])
        out.append({
            "t": k[0],
            "c": float(k[4]),
            "qvol": round(qv),
            "net": round(2 * tb - qv),
            "n": int(k[8]) if len(k) > 8 else None,
            "tbq": round(tb),
        })
    return out


BN_URL = "https://crypto-data-blond.vercel.app/api/bn"


def binance_fut(base):
    """Ф'ючерси Binance через нашу функцію Vercel у Франкфурті (ключ BN_KEY у секретах)."""
    key = os.environ.get("BN_KEY")
    if not key:
        return None, "no BN_KEY"
    try:
        d = get(BN_URL + "?k=" + urllib.parse.quote(key, safe="") + "&s=" + urllib.parse.quote(base, safe=""), timeout=60)
        return (d.get(base) if isinstance(d, dict) else d), None
    except Exception as e:  # noqa: BLE001
        return None, str(e)[:160]


def watch_symbol(sym):
    res = {"symbol": sym, "updated": now_iso()}
    bf, bf_err = binance_fut(sym[:-4] if sym.endswith("USDT") else sym)
    res["binance_fut"] = bf
    if bf_err:
        res["binance_fut_err"] = bf_err
    p = "symbol=" + sym + "&period=5m&limit=96"
    endpoints = {
        "oi": "/futures/data/openInterestHist?" + p,
        "ls_crowd": "/futures/data/globalLongShortAccountRatio?" + p,
        "ls_top_acc": "/futures/data/topLongShortAccountRatio?" + p,
        "ls_top_pos": "/futures/data/topLongShortPositionRatio?" + p,
        "taker": "/futures/data/takerlongshortRatio?" + p,
    }
    errs = {}
    for k, path in endpoints.items():
        d, err = safe(FAPI + path)
        if err:
            errs[k] = err
            continue
        if k == "oi":
            res[k] = [{"t": x["timestamp"], "oi": float(x["sumOpenInterest"]),
                       "oi_usd": round(float(x["sumOpenInterestValue"]))} for x in d]
        elif k == "taker":
            res[k] = [{"t": x["timestamp"], "buy": float(x["buyVol"]),
                       "sell": float(x["sellVol"])} for x in d]
        else:
            res[k] = [{"t": x["timestamp"], "r": float(x["longShortRatio"]),
                       "long": float(x["longAccount"] if "longAccount" in x else x.get("longPosition", 0))}
                      for x in d]
    fk, err = safe(FAPI + "/fapi/v1/klines?symbol=" + sym + "&interval=5m&limit=144")
    if fk:
        res["fut_flow_5m"] = netflow_from_klines(fk)
    else:
        errs["fut_klines"] = err
    sk, err = safe(SAPI + "/api/v3/klines?symbol=" + sym + "&interval=5m&limit=144")
    if sk is None:
        sk, err = safe("https://data-api.binance.vision/api/v3/klines?symbol=" + sym + "&interval=5m&limit=144")
    if sk:
        res["spot_flow_5m"] = netflow_from_klines(sk)
    else:
        errs["spot_klines"] = err
    fr, err = safe(FAPI + "/fapi/v1/fundingRate?symbol=" + sym + "&limit=100")
    if fr:
        res["funding_hist"] = [{"t": x["fundingTime"], "r": round(float(x["fundingRate"]) * 100, 4)} for x in fr]
    for iv, lim in (("15m", 96), ("1h", 72)):
        k2, _ = safe("https://data-api.binance.vision/api/v3/klines?symbol=" + sym + "&interval=" + iv + "&limit=" + str(lim))
        if k2:
            res["spot_flow_" + iv] = netflow_from_klines(k2)
    res["spot_ticker"] = spot_ticker(sym)
    if "spot_flow_5m" not in res:
        try:
            res["alt_spot"] = alt_spot(sym)
        except Exception as e:  # noqa: BLE001
            res["alt_spot"] = {"crash": type(e).__name__ + ": " + str(e)[:200]}
    at, _ = safe("https://data-api.binance.vision/api/v3/aggTrades?symbol=" + sym + "&limit=1000")
    if at:
        res["spot_trades"] = [[x["T"], round(float(x["p"]) * float(x["q"]), 2), 0 if x["m"] else 1] for x in at]
    bk, _ = safe("https://data-api.binance.vision/api/v3/depth?symbol=" + sym + "&limit=1000")
    if bk:
        res["spot_book"] = {"bids": bk["bids"], "asks": bk["asks"]}
    res["okx"] = okx_symbol(sym)
    res["gate"] = gate_symbol(sym)
    if errs:
        res["errors"] = errs
    return res


OKX = "https://www.okx.com"


def okx_symbol(sym):
    """Ф'ючерсні дані з OKX (працює з серверів GitHub, на відміну від Binance)."""
    base = sym[:-4] if sym.endswith("USDT") else sym
    inst = base + "-USDT-SWAP"
    q = "instId=" + inst
    eps = {
        "ticker": "/api/v5/market/ticker?" + q,
        "funding": "/api/v5/public/funding-rate?" + q,
        "funding_hist": "/api/v5/public/funding-rate-history?" + q + "&limit=100",
        "oi_hist": "/api/v5/rubik/stat/contracts/open-interest-history?" + q + "&period=5m&limit=96",
        "ls_crowd": "/api/v5/rubik/stat/contracts/long-short-account-ratio-contract?" + q + "&period=5m&limit=96",
        "ls_top_acc": "/api/v5/rubik/stat/contracts/long-short-account-ratio-contract-top-trader?" + q + "&period=5m&limit=96",
        "ls_top_pos": "/api/v5/rubik/stat/contracts/long-short-position-ratio-contract-top-trader?" + q + "&period=5m&limit=96",
        "taker": "/api/v5/rubik/stat/taker-volume-contract?" + q + "&period=5m&unit=2&limit=96",
    }
    out, errs = {"inst": inst}, {}
    for k, path in eps.items():
        d, err = safe(OKX + path)
        if err:
            errs[k] = err
        elif str(d.get("code")) != "0":
            errs[k] = (d.get("msg") or "code " + str(d.get("code")))[:100]
        else:
            out[k] = d.get("data")
        time.sleep(0.25)
    if errs:
        out["errors"] = errs
    return out


GATE = "https://api.gateio.ws/api/v4/futures/usdt"


def gate_symbol(sym):
    """Ф'ючерси Gate: OI, L/S натовпу й топів, ліквідації, фандинг."""
    base = sym[:-4] if sym.endswith("USDT") else sym
    c = base + "_USDT"
    out, errs = {"contract": c}, {}
    eps = {
        "info": "/contracts/" + c,
        "stats_5m": "/contract_stats?contract=" + c + "&interval=5m&limit=144",
        "stats_15m": "/contract_stats?contract=" + c + "&interval=15m&limit=192",
        "stats_1h": "/contract_stats?contract=" + c + "&interval=1h&limit=168",
        "book": "/order_book?contract=" + c + "&limit=100&interval=0",
        "funding_hist": "/funding_rate?contract=" + c + "&limit=100",
    }
    for k, path in eps.items():
        d, err = safe(GATE + path)
        if err:
            errs[k] = err
            continue
        if k == "info":
            keep = ("funding_rate", "funding_rate_indicative", "funding_interval", "mark_price",
                    "index_price", "last_price", "position_size", "long_users", "short_users",
                    "trade_size", "funding_next_apply")
            out[k] = {x: d.get(x) for x in keep}
        else:
            out[k] = d
        time.sleep(0.2)
    if errs:
        out["errors"] = errs
    return out


def bucket_trades(trades, step=900):
    """trades: (ts_sec, usd, is_buy) -> 15m бакети з чистим припливом."""
    b = {}
    for ts, usd, buy in trades:
        k = int(ts // step * step)
        x = b.setdefault(k, {"t": k, "buy": 0.0, "sell": 0.0})
        x["buy" if buy else "sell"] += usd
    out = sorted(b.values(), key=lambda x: x["t"])
    for x in out:
        x["net"] = round(x["buy"] - x["sell"])
        x["buy"], x["sell"] = round(x["buy"]), round(x["sell"])
    return out


def alt_spot(sym):
    """Спот-угоди з Gate, MEXC і DEX (GeckoTerminal), коли на Binance-споті монети немає."""
    base = sym[:-4] if sym.endswith("USDT") else sym
    out = {}
    d, err = safe("https://api.gateio.ws/api/v4/spot/trades?currency_pair=" + base + "_USDT&limit=1000")
    if isinstance(d, list) and d:
        tr = [(float(x["create_time_ms"]) / 1000, float(x["amount"]) * float(x["price"]), x["side"] == "buy") for x in d]
        out["gate"] = {"from": min(t[0] for t in tr), "flow_15m": bucket_trades(tr)}
    else:
        out["gate_err"] = err
    d, err = safe("https://api.mexc.com/api/v3/trades?symbol=" + base + "USDT&limit=1000")
    if isinstance(d, list) and d:
        tr = [(x["time"] / 1000, float(x["quoteQty"]), not x["isBuyerMaker"]) for x in d]
        out["mexc"] = {"from": min(t[0] for t in tr), "flow_15m": bucket_trades(tr)}
    else:
        out["mexc_err"] = err
    try:
        out.update(dex_flow(base))
    except Exception as e:  # noqa: BLE001
        out["dex_err"] = type(e).__name__ + ": " + str(e)[:150]
    return out


def dex_flow(base):
    out = {}
    q, err = safe("https://api.geckoterminal.com/api/v2/search/pools?query=" + base)
    if q and q.get("data"):
        pools = [p for p in q["data"] if p["attributes"]["name"].upper().startswith(base + " /")]
        pools.sort(key=lambda p: float(p["attributes"].get("reserve_in_usd") or 0), reverse=True)
        dex = []
        for p in pools[:2]:
            net, addr = p["id"].split("_", 1)
            t, e2 = safe("https://api.geckoterminal.com/api/v2/networks/" + net + "/pools/" + addr + "/trades")
            if not t:
                continue
            tr = []
            for x in t.get("data", []):
                a = x["attributes"]
                ts = datetime.strptime(a["block_timestamp"][:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc).timestamp()
                tr.append((ts, float(a.get("volume_in_usd") or 0), a.get("kind") == "buy"))
            oh, _ = safe("https://api.geckoterminal.com/api/v2/networks/" + net + "/pools/" + addr + "/ohlcv/minute?aggregate=15&limit=100")
            time.sleep(1.5)
            ohlcv = (oh or {}).get("data", {}).get("attributes", {}).get("ohlcv_list") if oh else None
            if tr:
                dex.append({"pool": p["attributes"]["name"], "network": net, "address": addr,
                            "txns": p["attributes"].get("transactions"),
                            "vol": p["attributes"].get("volume_usd"),
                            "ohlcv_15m": ohlcv,
                            "reserve_usd": round(float(p["attributes"].get("reserve_in_usd") or 0)),
                            "from": min(x[0] for x in tr), "flow_15m": bucket_trades(tr)})
            time.sleep(1.5)
        out["dex"] = dex
    else:
        out["dex_err"] = err or "no pools"
    return out


def hyperliquid_all():
    d, err = safe("https://api.hyperliquid.xyz/info", post={"type": "metaAndAssetCtxs"})
    if err:
        return None, err
    meta, ctxs = d
    rows = []
    for a, c in zip(meta["universe"], ctxs):
        try:
            rows.append({
                "coin": a["name"],
                "px": float(c["markPx"]),
                "funding_1h": round(float(c["funding"]) * 100, 5),
                "oi_usd": round(float(c["openInterest"]) * float(c["markPx"])),
                "vol24_usd": round(float(c["dayNtlVlm"])),
                "prev_day_px": float(c["prevDayPx"]),
            })
        except (KeyError, TypeError, ValueError):
            continue
    rows.sort(key=lambda r: r["funding_1h"])
    return {"updated": now_iso(), "rows": rows}, None


def spot_ticker(sym):
    d, err = safe("https://data-api.binance.vision/api/v3/ticker/24hr?symbol=" + sym)
    if err:
        return None
    return {"price": float(d["lastPrice"]), "chg24": float(d["priceChangePercent"]),
            "qvol24": round(float(d["quoteVolume"])), "high": float(d["highPrice"]),
            "low": float(d["lowPrice"])}


def accum_scan():
    """Шукає монети біля дна, де спот почав купувати, а топи на ф'ючерсах заходять у лонг."""
    vis = "https://data-api.binance.vision/api/v3"
    spot, err = safe(vis + "/ticker/24hr")
    gt, err2 = safe(GATE + "/tickers")
    if not spot or not gt:
        return {"error": err or err2}
    gate = {x["contract"]: x for x in gt}
    cands = []
    for t in spot:
        s = t["symbol"]
        if not s.endswith("USDT") or s in ("USDCUSDT", "FDUSDUSDT", "TUSDUSDT"):
            continue
        base = s[:-4]
        if base + "_USDT" not in gate:
            continue
        qv = float(t["quoteVolume"])
        if qv < 500_000:
            continue
        cands.append((s, base, qv, float(t["priceChangePercent"])))
    rows = []
    for s, base, qv, chg in cands:
        kl, _ = safe(vis + "/klines?symbol=" + s + "&interval=15m&limit=96")
        st, _ = safe(GATE + "/contract_stats?contract=" + base + "_USDT&interval=1h&limit=168")
        time.sleep(0.12)
        if not kl or not st or len(kl) < 40 or len(st) < 30:
            continue
        vols = [float(k[7]) for k in kl]
        nets = [2 * float(k[10]) - float(k[7]) for k in kl]
        greens = sum(1 for k in kl[-8:] if float(k[4]) >= float(k[1]))
        prev = vols[:-8]
        avg2h = (sum(prev) / len(prev)) * 8 if prev else 0
        v2h = sum(vols[-8:])
        px = [float(x["mark_price"]) for x in st if float(x["mark_price"]) > 0]
        lo7, hi7, cur = min(px), max(px), float(kl[-1][4])
        a, b6, b24 = st[-1], st[-7], st[-25] if len(st) >= 25 else st[0]
        g = gate[base + "_USDT"]
        rows.append({
            "s": s, "price": cur, "chg24": chg, "qvol24": round(qv),
            "from_low7": round((cur / lo7 - 1) * 100, 1), "from_high7": round((cur / hi7 - 1) * 100, 1),
            "chg2h": round((cur / float(kl[-9][4]) - 1) * 100, 1),
            "spot_vol_ratio": round(v2h / avg2h, 2) if avg2h else None,
            "spot_net2h": round(sum(nets[-8:])), "spot_net6h": round(sum(nets[-24:])),
            "spot_net24h": round(sum(nets)), "greens8": greens,
            "top_acc": round(a["top_lsr_account"], 2), "top_acc_d6": round(a["top_lsr_account"] - b6["top_lsr_account"], 2),
            "top_size": round(a["top_lsr_size"], 2), "top_size_d6": round(a["top_lsr_size"] - b6["top_lsr_size"], 2),
            "crowd": round(a["lsr_account"], 2), "crowd_d6": round(a["lsr_account"] - b6["lsr_account"], 2),
            "oi_usd": round(a["open_interest_usd"]), "oi_d6_pct": round((a["open_interest_usd"] / b6["open_interest_usd"] - 1) * 100, 1) if b6["open_interest_usd"] else None,
            "oi_d24_pct": round((a["open_interest_usd"] / b24["open_interest_usd"] - 1) * 100, 1) if b24["open_interest_usd"] else None,
            "funding": round(float(g.get("funding_rate") or 0) * 100, 4),
        })
    # капіталізація з CoinGecko (збіг за тикером і ціною)
    cg = {}
    for page in range(1, 7):
        d, e = safe("https://api.coingecko.com/api/v3/coins/markets?vs_currency=usd&order=market_cap_desc&per_page=250&page=" + str(page))
        if not isinstance(d, list):
            break
        for c in d:
            cg.setdefault(c["symbol"].upper(), []).append(c)
        time.sleep(2.5)
    for r in rows:
        base = r["s"][:-4]
        best = None
        for c in cg.get(base, []):
            p = c.get("current_price") or 0
            if p and abs(p / r["price"] - 1) < 0.08:
                if best is None or (c.get("market_cap") or 0) > (best.get("market_cap") or 0):
                    best = c
        if best:
            r["mcap"] = best.get("market_cap")
            r["fdv"] = best.get("fully_diluted_valuation")
            r["cg_id"] = best.get("id")
    return {"updated": now_iso(), "count": len(rows), "cg_coins": sum(len(v) for v in cg.values()), "rows": rows}


def cg_mcaps():
    cg = {}
    for page in range(1, 7):
        d, e = safe("https://api.coingecko.com/api/v3/coins/markets?vs_currency=usd&order=market_cap_desc&per_page=250&page=" + str(page))
        if not isinstance(d, list):
            break
        for c in d:
            cg.setdefault(c["symbol"].upper(), []).append(c)
        time.sleep(2.5)
    return cg


def accum30_scan(ndays=31):
    """30 днів: стабільні спот-покупки (і великі угоди) без великого пампу."""
    vis = "https://data-api.binance.vision/api/v3"
    spot, err = safe(vis + "/ticker/24hr")
    gt, err2 = safe(GATE + "/tickers")
    if not spot or not gt:
        return {"error": err or err2}
    gate = {x["contract"]: x for x in gt}
    cg = cg_mcaps()
    rows = []
    for t in spot:
        s = t["symbol"]
        if not s.endswith("USDT") or s in ("USDCUSDT", "FDUSDUSDT", "TUSDUSDT"):
            continue
        base = s[:-4]
        if float(t["quoteVolume"]) < 300_000:
            continue
        price = float(t["lastPrice"])
        mc = None
        for c in cg.get(base, []):
            p = c.get("current_price") or 0
            if p and abs(p / price - 1) < 0.08 and (mc is None or (c.get("market_cap") or 0) > mc):
                mc = c.get("market_cap") or 0
        if not mc or mc < 20e6 or mc > 400e6:
            continue
        kl, _ = safe(vis + "/klines?symbol=" + s + "&interval=1d&limit=" + str(ndays))
        time.sleep(0.1)
        if not kl or len(kl) < min(25, ndays - 6):
            continue
        days = []
        for k in kl:
            qv, tb, n = float(k[7]), float(k[10]), int(k[8])
            days.append({"t": k[0], "o": float(k[1]), "h": float(k[2]), "l": float(k[3]), "c": float(k[4]),
                         "qv": round(qv), "net": round(2 * tb - qv), "n": n, "avg": round(qv / n, 1) if n else 0})
        row = {"s": s, "mcap": mc, "price": price, "days": days}
        if base + "_USDT" in gate:
            st, _ = safe(GATE + "/contract_stats?contract=" + base + "_USDT&interval=1d&limit=31")
            time.sleep(0.1)
            if st:
                row["gate_1d"] = [{"t": x["time"], "crowd": round(x["lsr_account"], 3), "top_acc": round(x["top_lsr_account"], 3),
                                   "top_size": round(x["top_lsr_size"], 3), "oi": round(x["open_interest_usd"])} for x in st]
            row["funding"] = round(float(gate[base + "_USDT"].get("funding_rate") or 0) * 100, 4)
        rows.append(row)
    return {"updated": now_iso(), "count": len(rows), "rows": rows}


def squeeze_scan():
    """Сетап як CKB перед ракетою: фандинг у мінусі, натовп у шортах, спот потроху купує, лої вище.
    Зберігає сирі ряди за 72 год — оцінка рахується окремо."""
    vis = "https://data-api.binance.vision/api/v3"
    spot, err = safe(vis + "/ticker/24hr")
    gt, err2 = safe(GATE + "/tickers")
    gc, _ = safe(GATE + "/contracts")
    if not spot or not gt:
        return {"error": err or err2}
    gate = {x["contract"]: x for x in gt}
    interval = {c["name"]: c.get("funding_interval") for c in (gc or [])}
    rows, skipped = [], 0
    for t in spot:
        s = t["symbol"]
        if not s.endswith("USDT") or s in ("USDCUSDT", "FDUSDUSDT", "TUSDUSDT", "BTCUSDT", "ETHUSDT"):
            continue
        base = s[:-4]
        c = base + "_USDT"
        if c not in gate or float(t["quoteVolume"]) < 200_000:
            continue
        try:
            kl, _ = safe(vis + "/klines?symbol=" + s + "&interval=1h&limit=72")
            st, _ = safe(GATE + "/contract_stats?contract=" + c + "&interval=1h&limit=72")
            fh, _ = safe(GATE + "/funding_rate?contract=" + c + "&limit=24")
            time.sleep(0.12)
            if not isinstance(kl, list) or not isinstance(st, list) or len(kl) < 48 or len(st) < 24:
                skipped += 1
                continue
            rows.append({
                "s": s, "price": float(t["lastPrice"]), "qvol24": round(float(t["quoteVolume"])),
                "fund_now": float(gate[c].get("funding_rate") or 0), "fund_int": interval.get(c),
                "fh": [[x["t"], float(x["r"])] for x in (fh if isinstance(fh, list) else [])],
                "k": [[k[0] // 1000, float(k[4]), float(k[3]), float(k[2]), round(float(k[7])),
                       round(2 * float(k[10]) - float(k[7])), int(k[8])] for k in kl],
                "g": [[x["time"], round(x["lsr_account"], 3), round(x["top_lsr_size"], 3),
                       round(x["open_interest_usd"]), round(x.get("long_liq_usd", 0)), round(x.get("short_liq_usd", 0))] for x in st],
            })
        except Exception:  # noqa: BLE001
            skipped += 1
    return {"updated": now_iso(), "count": len(rows), "skipped": skipped, "rows": rows}


def smart_scan(n=30, src="accum30_scan.json"):
    """Кандидати з ACCUM30 (спот-накопичення за місяць) + ф'ючерси Binance через Vercel."""
    try:
        with open(os.path.join(DATA, src), encoding="utf-8") as f:
            acc = json.load(f)
    except Exception as e:  # noqa: BLE001
        return {"error": "no accum30: " + str(e)}
    cands = []
    for r in acc.get("rows", []):
        ds = r.get("days") or []
        if len(ds) < 25 or not r.get("mcap"):
            continue
        hi, px = max(x["h"] for x in ds), ds[-1]["c"]
        lo = min(x["l"] for x in ds)
        if px / lo > 2.2:      # вже злетіла більш ніж удвічі від мінімуму періоду — не наш сетап
            continue
        net30 = sum(x["net"] for x in ds)
        cands.append((net30 / r["mcap"], r["s"]))
    cands.sort(reverse=True)
    syms = [s for _, s in cands[:n]]
    key = os.environ.get("BN_KEY")
    out = {"updated": now_iso(), "accum_updated": acc.get("updated"), "symbols": syms, "fut": {}, "errors": {}}
    for i in range(0, len(syms), 3):
        part = [x[:-4] for x in syms[i:i + 3]]
        try:
            d = get(BN_URL + "?k=" + urllib.parse.quote(key or "", safe="") + "&s=" + ",".join(part), timeout=60)
            for b in part:
                v = d.get(b) if isinstance(d, dict) else None
                if v:
                    out["fut"][b] = {k: v.get(k) for k in ("premium", "funding_hist", "oi_1h", "crowd_1h", "top_acc_1h", "top_pos_1h", "taker_1h")}
        except Exception as e:  # noqa: BLE001
            out["errors"][",".join(part)] = str(e)[:120]
    return out


def short_scan(n=30):
    """Кандидати на шорт за перевіркою на історії: монета сильно відскочила/злетіла (від 90д дна >40% або 30д >+20%),
    далі — ф'ючерси Binance (чи виходять топи, фандинг, OI)."""
    vis = "https://data-api.binance.vision/api/v3"
    spot, err = safe(vis + "/ticker/24hr")
    if not spot:
        return {"error": err}
    skip = ("USDCUSDT", "FDUSDUSDT", "TUSDUSDT", "USD1USDT", "USDEUSDT", "PAXGUSDT", "XAUTUSDT", "EURUSDT", "BTCUSDT", "ETHUSDT")
    cands = []
    for t in spot:
        sname = t["symbol"]
        if not sname.endswith("USDT") or sname in skip or float(t["quoteVolume"]) < 1_500_000:
            continue
        kl, _ = safe(vis + "/klines?symbol=" + sname + "&interval=1d&limit=91")
        time.sleep(0.05)
        if not isinstance(kl, list) or len(kl) < 35:
            continue
        c = [float(k[4]) for k in kl]; lo = min(float(k[3]) for k in kl)
        px = c[-1]; r30 = px / c[-31] - 1; r7 = px / c[-8] - 1
        net7 = sum(2 * float(k[10]) - float(k[7]) for k in kl[-7:]); qv7 = sum(float(k[7]) for k in kl[-7:])
        if px / lo - 1 > 0.4 or r30 > 0.2:
            cands.append({"s": sname, "px": px, "from_lo90": round(px / lo - 1, 3), "ret30": round(r30, 3), "ret7": round(r7, 3),
                          "spot_net7_pct": round(net7 / qv7 * 100, 1) if qv7 else 0, "qv24": round(float(t["quoteVolume"]))})
    cands.sort(key=lambda x: -max(x["from_lo90"], x["ret30"] * 2))
    cands = cands[:n]
    key = os.environ.get("BN_KEY")
    fut = {}
    for i in range(0, len(cands), 3):
        part = [x["s"][:-4] for x in cands[i:i + 3]]
        try:
            d = get(BN_URL + "?k=" + urllib.parse.quote(key or "", safe="") + "&s=" + ",".join(part), timeout=60)
            for b in part:
                v = d.get(b) if isinstance(d, dict) else None
                if v and isinstance(v.get("top_pos_1h"), list):
                    fut[b] = {k: v.get(k) for k in ("premium", "funding_hist", "oi_1h", "crowd_1h", "top_acc_1h", "top_pos_1h", "taker_1h")}
        except Exception as e:  # noqa: BLE001
            pass
    return {"updated": now_iso(), "cands": cands, "fut": fut}


def cand_scan():
    """Кандидати за правилами, що витримали перевірку на історії (research/HYPOTHESES.md).
    Шорт: S8 (фандинг повернувся до нуля після пампу), S1b (мінусовий фандинг + OI росте + ціна тримається), S5 (+20% за добу, OI падає).
    Лонг: пробій 20-денного максимуму з бази (<40% від 90-денного дна) — тільки при BTC вище MA50."""
    key = urllib.parse.quote(os.environ.get("BN_KEY") or "", safe="")
    sc = get(BN_URL + "?k=" + key + "&scan=1", timeout=60)
    if not isinstance(sc, dict) or "BTCUSDT" not in sc:
        return {"error": "scan failed", "raw": str(sc)[:200]}
    bd = [x[2] for x in sc["BTCUSDT"]["d"]]
    btc_up = bd[-1] > sum(bd[-50:]) / 50
    coins = {}
    for sy, r in sc.items():
        d = r.get("d") or []
        if len(d) < 30 or sy in ("BTCUSDT", "ETHUSDT", "USDCUSDT", "BTCDOMUSDT"):
            continue
        px = r["px"]; lo90 = min(x[1] for x in d); hi20 = max(x[0] for x in d[-21:-1])
        coins[sy] = {"px": px, "chg24": r["chg24"], "qv24": r["qv24"], "fund": round(r["fund"] * 100, 4),
                     "from_lo90": round(px / lo90 - 1, 3), "r7": round(px / d[-8][2] - 1, 3), "hi20": hi20, "lo90": lo90,
                     "brk20": px > hi20, "hi7": max(x[0] for x in d[-7:]), "lo7": min(x[1] for x in d[-7:]), "hi90": max(x[0] for x in d)}
    pre = [s for s, c in coins.items() if c["r7"] >= 0.30 or c["chg24"] >= 20 or c["fund"] <= -0.05]
    pre = sorted(pre, key=lambda s: -coins[s]["qv24"])[:60]
    det = {}
    for i in range(0, len(pre), 12):
        part = [s[:-4] for s in pre[i:i + 12]]
        try:
            d = get(BN_URL + "?k=" + key + "&lite=" + ",".join(part), timeout=60)
            if isinstance(d, dict):
                det.update(d)
        except Exception:  # noqa: BLE001
            pass
    shorts = []
    for s in pre:
        v = det.get(s[:-4]) or {}
        c = coins[s]
        k = v.get("klines_1h"); oi = v.get("oi_1h"); fh = v.get("funding_hist")
        if not (isinstance(k, list) and isinstance(oi, list) and isinstance(fh, list)) or len(k) < 170 or len(oi) < 25 or not fh:
            continue
        cl = [float(x[4]) for x in k]
        r24 = cl[-1] / cl[-25] - 1; r168 = cl[-1] / cl[-169] - 1
        o = [float(x["sumOpenInterest"]) for x in oi]
        oi24 = o[-1] / o[-25] - 1; oi6 = o[-1] / o[-7] - 1
        now_ms = int(fh[-1]["fundingTime"])
        f72 = [float(x["fundingRate"]) * 100 for x in fh if int(x["fundingTime"]) >= now_ms - 72 * 3600 * 1000]
        f_last = float(fh[-1]["fundingRate"]) * 100
        tp = [float(x["longShortRatio"]) for x in (v.get("top_pos_1h") or [])] if isinstance(v.get("top_pos_1h"), list) else []
        tags = []
        if min(f72) < -0.03 and f_last >= 0 and r168 >= 0.30:
            tags.append("S8")
        if f_last <= -0.05 and oi24 >= 0.15 and r24 >= 0:
            tags.append("S1b")
        if r24 >= 0.20 and oi6 <= -0.10:
            tags.append("S5")
        near = []
        if r168 >= 0.30 and min(f72) < -0.03 and f_last < 0:
            near.append("S8 чекає: фандинг ще мінус (%.3f)" % f_last)
        row = dict(c, s=s, r24=round(r24, 3), r168=round(r168, 3), oi24=round(oi24, 3), oi6=round(oi6, 3), f_last=round(f_last, 4),
                   f_min72=round(min(f72), 4), n_fund72=len(f72), tags=tags, near=near,
                   toppos=round(tp[-1], 2) if tp else None, dtop24=round(tp[-1] - tp[-25], 2) if len(tp) > 25 else None,
                   h72=max(float(x[2]) for x in k[-72:]), l72=min(float(x[3]) for x in k[-72:]), h24=max(float(x[2]) for x in k[-24:]),
                   l24=min(float(x[3]) for x in k[-24:]))
        if tags or near:
            shorts.append(row)
    longs = [dict(c, s=s) for s, c in coins.items() if c["brk20"] and c["from_lo90"] < 0.40 and c["r7"] < 0.30 and c["fund"] > -0.02]
    longs.sort(key=lambda x: -x["qv24"])
    return {"updated": now_iso(), "btc_up": btc_up, "btc": bd[-1], "btc_ma50": round(sum(bd[-50:]) / 50), "universe": len(coins), "prefiltered": len(pre),
            "detailed": len(det), "shorts": shorts, "long_setups": longs[:40]}


def funding_scan(symbols):
    now_ms = int(time.time() * 1000)
    d7, d30 = now_ms - 7 * 86400000, now_ms - 30 * 86400000
    rows = []
    for s in symbols:
        fr, err = safe(FAPI + "/fapi/v1/fundingRate?symbol=" + s + "&limit=200&startTime=" + str(d30))
        if not fr:
            continue
        a30 = sum(float(x["fundingRate"]) for x in fr) * 100
        a7 = sum(float(x["fundingRate"]) for x in fr if x["fundingTime"] >= d7) * 100
        rows.append({"s": s, "acc7": round(a7, 3), "acc30": round(a30, 3), "n": len(fr)})
        time.sleep(0.15)
    rows.sort(key=lambda r: r["acc30"])
    return {"updated": now_iso(), "rows": rows}


def main():
    status = {"updated": now_iso(), "sources": probe()}
    mk, err = market()
    if mk:
        write(os.path.join(DATA, "market.json"), mk)
        status["market"] = "ok"
    else:
        status["market"] = err

    hl, err = hyperliquid_all()
    if hl:
        write(os.path.join(DATA, "hyperliquid.json"), hl)
        status["hyperliquid"] = "ok"
    else:
        status["hyperliquid"] = err

    # Запит: request.txt (монети за проханням, + слово SCAN для накопиченого фандингу)
    req_path = os.path.join(ROOT, "request.txt")
    watch, force_scan = [], False
    if os.path.exists(req_path):
        with open(req_path, encoding="utf-8") as f:
            for l in f:
                l = l.strip().upper()
                if not l or l.startswith("#"):
                    continue
                if l == "GATELIST":
                    gl, _ = safe(GATE + "/contracts")
                    if gl:
                        write(os.path.join(DATA, "gate_contracts.json"), [c["name"] for c in gl])
                    continue
                if l.startswith("W "):
                    for sy in l[2:].split():
                        sy = sy if sy.endswith("USDT") else sy + "USDT"
                        wk, _ = safe("https://data-api.binance.vision/api/v3/klines?symbol=" + sy + "&interval=1w&limit=110")
                        dk, _ = safe("https://data-api.binance.vision/api/v3/klines?symbol=" + sy + "&interval=1d&limit=200")
                        if wk:
                            write(os.path.join(DATA, "weekly", sy + ".json"),
                                  {"w": [[k[0], float(k[1]), float(k[2]), float(k[3]), float(k[4]), round(float(k[7]))] for k in wk],
                                   "d": [[k[0], float(k[1]), float(k[2]), float(k[3]), float(k[4]), round(float(k[7])), round(2 * float(k[10]) - float(k[7]))] for k in (dk or [])]})
                        time.sleep(0.2)
                    continue
                if l == "ACCUM90":
                    write(os.path.join(DATA, "accum90_scan.json"), accum30_scan(91))
                    continue
                if l == "SMART90":
                    try:
                        write(os.path.join(DATA, "smart90_scan.json"), smart_scan(30, "accum90_scan.json"))
                    except Exception as e:  # noqa: BLE001
                        status["smart"] = "crash: " + str(e)[:200]
                    continue
                if l == "ACCUM30":
                    write(os.path.join(DATA, "accum30_scan.json"), accum30_scan())
                    continue
                if l.startswith("TRACE "):
                    parts = l.split()   # TRACE SYM 0xADDR [hours] [chain]
                    try:
                        import onchain
                        hrs = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 24
                        ch = parts[4].lower() if len(parts) > 4 else "ethereum"
                        write(os.path.join(DATA, "trace", parts[1] + "_" + parts[2].lower()[:10] + ".json"),
                              onchain.trace(parts[1], parts[2].lower(), hrs, ch))
                        status["trace"] = "ok"
                    except Exception as e:  # noqa: BLE001
                        status["trace"] = "crash: " + type(e).__name__ + ": " + str(e)[:200]
                    continue
                if l.startswith("HUBS "):
                    parts = l.split()
                    hrs = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 24
                    try:
                        import onchain
                        ch = parts[3].lower() if len(parts) > 3 else "binance-smart-chain"
                        write(os.path.join(DATA, "hubs", parts[1] + "_" + ch[:3] + ".json"), onchain.hubs_report(parts[1], hrs, ch))
                        status["hubs"] = "ok"
                    except Exception as e:  # noqa: BLE001
                        status["hubs"] = "crash: " + type(e).__name__ + ": " + str(e)[:200]
                    continue
                if l.startswith("WFLOW"):
                    parts = l.split()
                    hrs = int(parts[-1]) if parts[-1].isdigit() else 12
                    syms = [x for x in parts[1:] if not x.isdigit()]
                    try:
                        import onchain
                        write(os.path.join(DATA, "wflow.json"), onchain.wflow(syms, hrs))
                        status["wflow"] = "ok"
                    except Exception as e:  # noqa: BLE001
                        status["wflow"] = "crash: " + type(e).__name__ + ": " + str(e)[:200]
                    continue
                if l.startswith("XFLOW"):
                    parts = l.split()
                    hrs = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 3
                    try:
                        import onchain
                        write(os.path.join(DATA, "xflow.json"), onchain.xflow(hrs))
                        status["xflow"] = "ok"
                    except Exception as e:  # noqa: BLE001
                        status["xflow"] = "crash: " + type(e).__name__ + ": " + str(e)[:200]
                    continue
                if l.startswith("FLOW "):
                    parts = l.split()
                    hrs = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 24
                    ago = int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 0
                    try:
                        import onchain
                        write(os.path.join(DATA, "flow", parts[1] + ".json"), onchain.flow(parts[1], hrs, ago=ago, cap=300000))
                        status["flow"] = "ok"
                    except Exception as e:  # noqa: BLE001
                        status["flow"] = "crash: " + type(e).__name__ + ": " + str(e)[:200]
                    continue
                if l == "CAND":
                    try:
                        write(os.path.join(DATA, "cand_scan.json"), cand_scan())
                    except Exception as e:  # noqa: BLE001
                        status["cand"] = "crash: " + str(e)[:200]
                    continue
                if l == "SHORTS":
                    try:
                        write(os.path.join(DATA, "short_scan.json"), short_scan())
                    except Exception as e:  # noqa: BLE001
                        status["shorts"] = "crash: " + str(e)[:200]
                    continue
                if l == "SMART":
                    try:
                        write(os.path.join(DATA, "smart_scan.json"), smart_scan())
                    except Exception as e:  # noqa: BLE001
                        status["smart"] = "crash: " + str(e)[:200]
                    continue
                if l == "SQUEEZE":
                    try:
                        write(os.path.join(DATA, "squeeze_scan.json"), squeeze_scan())
                    except Exception as e:  # noqa: BLE001
                        status["squeeze"] = "crash: " + str(e)[:200]
                    continue
                if l == "ACCUM":
                    write(os.path.join(DATA, "accum_scan.json"), accum_scan())
                    continue
                if l == "SCAN":
                    force_scan = True
                elif l.startswith("ID "):
                    status["request_id"] = l[3:]
                else:
                    watch.append(l if l.endswith("USDT") else l + "USDT")
    status["watch"] = {}
    for sym in watch:
        try:
            r = watch_symbol(sym)
        except Exception as e:  # noqa: BLE001
            status["watch"][sym] = "crash: " + type(e).__name__ + ": " + str(e)[:200]
            continue
        write(os.path.join(WATCH_DIR, sym + ".json"), r)
        status["watch"][sym] = {"binance_errors": r.get("errors"), "okx_errors": bool(r["okx"].get("errors")),
                                "gate_errors": r["gate"].get("errors"),
                                "spot": "ok" if "spot_flow_5m" in r else "none"}

    scan_path = os.path.join(DATA, "funding_scan.json")
    due = True
    if os.path.exists(scan_path):
        due = time.time() - os.path.getmtime(scan_path) > 6 * 3600
        try:
            with open(scan_path, encoding="utf-8") as f:
                last = json.load(f)["updated"]
            due = (datetime.now(timezone.utc) - datetime.strptime(last, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)).total_seconds() > 6 * 3600
        except Exception:  # noqa: BLE001
            due = True
    if mk and force_scan:
        syms = [r["s"] for r in mk["rows"] if r["qvol24"] > 2_000_000]
        write(scan_path, funding_scan(syms))
        status["funding_scan"] = "updated"

    write(os.path.join(DATA, "status.json"), status)
    print(json.dumps(status, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
