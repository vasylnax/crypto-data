"""Інші біржі для сигналів v2 (VN1–VN4, research/HYPOTHESES.md 10.12.2026). Лише публічні дані.
python venue_collect.py trades — для угод research/replay/v2_trades.csv на Gate, MEXC, Bitget, OKX, Hyperliquid: годинні свічки
    [t-2, t+80], виплати фандингу, комісії біржі, знімок стакану для монет останніх 60 діб. Вихід /tmp/vc (гілка bt-venues).
python venue_collect.py gate — усі ф'ючерси Gate за ~180 діб: свічки, фандинг, OI (для монет із хоч однією годиною
    «фандинг <= -0.05% і ціна за добу >= 0»). Вихід /tmp/vg (гілка bt-gate)."""
import csv, gzip, json, math, os, re, sys, threading, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor

UA = {"User-Agent": "Mozilla/5.0 crypto-data", "Accept": "application/json"}
NOW = int(time.time()); HS = 3600; DAY = 86400
LOG = {"start": NOW, "err": {}}


class Pacer:
    def __init__(self, gap):
        self.gap, self.t, self.lock = gap, 0.0, threading.Lock()

    def wait(self):
        with self.lock:
            d = self.t + self.gap - time.time()
            if d > 0:
                time.sleep(d)
            self.t = time.time()


def get(u, pace, body=None, tries=5):
    for i in range(tries):
        pace.wait()
        try:
            h = dict(UA)
            if body is not None:
                h["Content-Type"] = "application/json"
            req = urllib.request.Request(u, headers=h, data=json.dumps(body).encode() if body is not None else None)
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code == 429 or e.code >= 500:
                time.sleep(2 + 3 * i); continue
            k = "%s %s" % (u.split("/")[2], e.code); LOG["err"][k] = LOG["err"].get(k, 0) + 1
            try:
                LOG["err"][k + " last"] = e.read()[:160].decode("utf8", "replace")
            except Exception:  # noqa: BLE001
                pass
            return None
        except Exception:  # noqa: BLE001
            time.sleep(1 + 2 * i)
    k = "%s fail" % u.split("/")[2]; LOG["err"][k] = LOG["err"].get(k, 0) + 1
    return None


def fl(x):
    try:
        return float(x)
    except Exception:  # noqa: BLE001
        return None


class Gate:
    key, pace, base = "gate", Pacer(0.07), "https://api.gateio.ws/api/v4/futures/usdt"
    fund_days, candle_h = 179, 9900

    def instruments(self):
        j = get(self.base + "/contracts", self.pace) or []
        j = [c for c in j if isinstance(c, dict) and c.get("name")]
        self.meta = {c["name"]: {k: c.get(k) for k in ("maker_fee_rate", "taker_fee_rate", "quanto_multiplier", "funding_interval", "create_time", "launch_time", "in_delisting")} for c in j}
        return set(self.meta)

    def name(self, cand):
        return cand + "_USDT"

    def candles(self, n, a, b):
        out = []
        while a < b:
            e = min(b, a + 1999 * HS)
            j = get("%s/candlesticks?contract=%s&interval=1h&from=%d&to=%d" % (self.base, n, a, e), self.pace)
            if not isinstance(j, list):
                return out or None
            out += [[int(x["t"]), fl(x["o"]), fl(x["h"]), fl(x["l"]), fl(x["c"]), fl(x.get("sum"))] for x in j]
            a = e + HS
        return sorted({x[0]: x for x in out}.values())

    def funding(self, n, a, b):
        out = []
        while a < b:
            j = get("%s/funding_rate?contract=%s&from=%d&to=%d&limit=1000" % (self.base, n, a, b), self.pace)
            if not isinstance(j, list) or not j:
                break
            out += [[int(x["t"]), fl(x["r"])] for x in j]
            if len(j) < 1000:
                break
            b = min(int(x["t"]) for x in j) - 1
        return sorted({x[0]: x for x in out}.values())

    def stats(self, n, a, b):
        out = []
        while a < b:
            j = get("%s/contract_stats?contract=%s&from=%d&interval=1h&limit=100" % (self.base, n, a), self.pace)
            if not isinstance(j, list) or not j:
                break
            out += [[int(x["time"]), fl(x.get("open_interest")), fl(x.get("open_interest_usd")), fl(x.get("mark_price"))] for x in j]
            nxt = max(int(x["time"]) for x in j) + HS
            if nxt <= a:
                break
            a = nxt
        return sorted({x[0]: x for x in out if x[0] <= b}.values())

    def book(self, n):
        j = get("%s/order_book?contract=%s&limit=100" % (self.base, n), self.pace)
        if not isinstance(j, dict):
            return None
        q = fl((self.meta.get(n) or {}).get("quanto_multiplier")) or 1.0
        return [[fl(x["p"]), fl(x["s"]) * q] for x in j.get("bids", [])], [[fl(x["p"]), fl(x["s"]) * q] for x in j.get("asks", [])]


class Mexc:
    key, pace, base = "mexc", Pacer(0.12), "https://contract.mexc.com/api/v1/contract"

    def instruments(self):
        j = get(self.base + "/detail", self.pace) or {}
        d = [c for c in (j.get("data") or []) if isinstance(c, dict)]
        self.meta = {c["symbol"]: {k: c.get(k) for k in ("makerFeeRate", "takerFeeRate", "contractSize", "openingTime", "createTime", "state")} for c in d}
        return set(self.meta)

    def name(self, cand):
        return cand + "_USDT"

    def candles(self, n, a, b):
        j = get("%s/kline/%s?interval=Min60&start=%d&end=%d" % (self.base, n, a, b), self.pace)
        d = (j or {}).get("data") if isinstance(j, dict) else None
        if not isinstance(d, dict):
            return None
        return [[int(t), fl(o), fl(h), fl(l), fl(c), fl(m)] for t, o, h, l, c, m in zip(d.get("time", []), d.get("open", []), d.get("high", []), d.get("low", []), d.get("close", []), d.get("amount", []))]

    def funding_all(self, n, oldest):
        out, p = [], 1
        while p <= 30:
            j = get("%s/funding_rate/history?symbol=%s&page_num=%d&page_size=1000" % (self.base, n, p), self.pace)
            d = (j or {}).get("data") if isinstance(j, dict) else None
            L = (d or {}).get("resultList") or []
            out += [[int(x["settleTime"]) // 1000, fl(x["fundingRate"])] for x in L]
            if not L or p >= ((d or {}).get("totalPage") or 0) or min(int(x["settleTime"]) for x in L) // 1000 < oldest:
                break
            p += 1
        return sorted({x[0]: x for x in out}.values())

    def book(self, n):
        j = get("%s/depth/%s?limit=100" % (self.base, n), self.pace)
        d = (j or {}).get("data") if isinstance(j, dict) else None
        if not isinstance(d, dict):
            return None
        q = fl((self.meta.get(n) or {}).get("contractSize")) or 1.0
        return [[fl(x[0]), fl(x[1]) * q] for x in d.get("bids", [])], [[fl(x[0]), fl(x[1]) * q] for x in d.get("asks", [])]


class Bitget:
    key, pace, base = "bitget", Pacer(0.08), "https://api.bitget.com/api/v2/mix/market"

    def instruments(self):
        j = get(self.base + "/contracts?productType=USDT-FUTURES", self.pace) or {}
        d = [c for c in (j.get("data") or []) if isinstance(c, dict)]
        self.meta = {c["symbol"]: {k: c.get(k) for k in ("makerFeeRate", "takerFeeRate", "launchTime", "fundInterval", "symbolStatus")} for c in d}
        return set(self.meta)

    def name(self, cand):
        return cand + "USDT"

    def candles(self, n, a, b):
        j = get("%s/history-candles?symbol=%s&productType=USDT-FUTURES&granularity=1H&startTime=%d&endTime=%d&limit=200" % (self.base, n, a * 1000, b * 1000), self.pace)
        d = (j or {}).get("data") if isinstance(j, dict) else None
        if d is None:
            return None
        return sorted([int(x[0]) // 1000, fl(x[1]), fl(x[2]), fl(x[3]), fl(x[4]), fl(x[6]) if len(x) > 6 else None] for x in d)

    def funding_all(self, n, oldest):
        out, p = [], 1
        while p <= 300:
            j = get("%s/history-fund-rate?symbol=%s&productType=USDT-FUTURES&pageSize=100&pageNo=%d" % (self.base, n, p), self.pace)
            L = (j or {}).get("data") or [] if isinstance(j, dict) else []
            out += [[int(x["fundingTime"]) // 1000, fl(x["fundingRate"])] for x in L]
            if len(L) < 100 or min(int(x["fundingTime"]) for x in L) // 1000 < oldest:
                break
            p += 1
        return sorted({x[0]: x for x in out}.values())

    def book(self, n):
        j = get("%s/merge-depth?symbol=%s&productType=USDT-FUTURES&limit=max" % (self.base, n), self.pace)
        d = (j or {}).get("data") if isinstance(j, dict) else None
        if not isinstance(d, dict):
            return None
        return [[fl(x[0]), fl(x[1])] for x in d.get("bids") or []], [[fl(x[0]), fl(x[1])] for x in d.get("asks") or []]


class Okx:
    key, pace, base = "okx", Pacer(0.22), "https://www.okx.com/api/v5"
    fund_days = 88

    def instruments(self):
        j = get(self.base + "/public/instruments?instType=SWAP", self.pace) or {}
        d = [c for c in (j.get("data") or []) if isinstance(c, dict) and c.get("settleCcy") == "USDT"]
        self.meta = {c["instId"]: {k: c.get(k) for k in ("ctVal", "listTime", "state")} for c in d}
        return set(self.meta)

    def name(self, cand):
        return cand + "-USDT-SWAP"

    def candles(self, n, a, b):
        j = get("%s/market/history-candles?instId=%s&bar=1H&after=%d&before=%d&limit=100" % (self.base, n, (b + 1) * 1000, (a - 1) * 1000), self.pace)
        d = (j or {}).get("data") if isinstance(j, dict) else None
        if d is None:
            return None
        return sorted([int(x[0]) // 1000, fl(x[1]), fl(x[2]), fl(x[3]), fl(x[4]), fl(x[7]) if len(x) > 7 else None] for x in d)

    def funding_all(self, n, oldest):
        out, after = [], None
        for _ in range(30):
            j = get("%s/public/funding-rate-history?instId=%s&limit=400%s" % (self.base, n, "&after=%d" % after if after else ""), self.pace)
            L = (j or {}).get("data") or [] if isinstance(j, dict) else []
            if not L:
                break
            out += [[int(x["fundingTime"]) // 1000, fl(x.get("realizedRate") or x.get("fundingRate"))] for x in L]
            after = min(int(x["fundingTime"]) for x in L)
            if after // 1000 < oldest or len(L) < 400:
                break
        return sorted({x[0]: x for x in out}.values())

    def book(self, n):
        j = get("%s/market/books?instId=%s&sz=400" % (self.base, n), self.pace)
        d = ((j or {}).get("data") or [None])[0] if isinstance(j, dict) else None
        if not isinstance(d, dict):
            return None
        q = fl((self.meta.get(n) or {}).get("ctVal")) or 1.0
        return [[fl(x[0]), fl(x[1]) * q] for x in d.get("bids", [])], [[fl(x[0]), fl(x[1]) * q] for x in d.get("asks", [])]


class Hl:
    key, pace, url = "hl", Pacer(1.15), "https://api.hyperliquid.xyz/info"
    candle_days = 205

    def instruments(self):
        j = get(self.url, self.pace, body={"type": "meta"}) or {}
        u = [c for c in (j.get("universe") or []) if isinstance(c, dict)]
        self.meta = {c["name"]: {"delisted": bool(c.get("isDelisted")), "maxLeverage": c.get("maxLeverage")} for c in u}
        return set(self.meta)

    def name(self, cand):
        return cand

    def candles(self, n, a, b):
        if a < NOW - self.candle_days * DAY:
            return []
        j = get(self.url, self.pace, body={"type": "candleSnapshot", "req": {"coin": n, "interval": "1h", "startTime": a * 1000, "endTime": b * 1000}})
        if not isinstance(j, list):
            return None
        return [[int(x["t"]) // 1000, fl(x["o"]), fl(x["h"]), fl(x["l"]), fl(x["c"]), fl(x.get("v"))] for x in j]

    def funding(self, n, a, b):
        j = get(self.url, self.pace, body={"type": "fundingHistory", "coin": n, "startTime": a * 1000, "endTime": b * 1000})
        if not isinstance(j, list):
            return None
        return [[int(x["time"]) // 1000, fl(x["fundingRate"])] for x in j]

    def book(self, n):
        j = get(self.url, self.pace, body={"type": "l2Book", "coin": n})
        if not isinstance(j, dict) or not j.get("levels"):
            return None
        b, a = j["levels"]
        return [[fl(x["px"]), fl(x["sz"])] for x in b], [[fl(x["px"]), fl(x["sz"])] for x in a]


def cands(sym):
    b = sym[:-4] if sym.endswith("USDT") else sym
    out = [b]
    m = re.match(r"^(1000000|100000|10000|1000|1M)(.+)$", b)
    if m:
        s = m.group(2); out += [s, "1000" + s, "k" + s, "1000000" + s, "1M" + s]
    return list(dict.fromkeys(out))


def match(c, t, px):
    """Чи та сама монета: закриття години t на біржі в межах 3% від ціни Binance × 10^k. Повертає k або None."""
    if not c:
        return None
    by = {x[0]: x for x in c}
    for tt in (t, t - HS, t + HS):
        x = by.get(tt)
        if x and x[4] and px > 0:
            r = math.log10(x[4] / px); k = round(r)
            if abs(r - k) < math.log10(1.03):
                return k
    return None


def depth(bk, pct=0.01):
    """$ у межах pct від середини: (покупці, продавці)."""
    if not bk or not bk[0] or not bk[1]:
        return None
    bids, asks = bk
    mid = (max(p for p, _ in bids) + min(p for p, _ in asks)) / 2
    return (round(sum(p * s for p, s in bids if p >= mid * (1 - pct))), round(sum(p * s for p, s in asks if p <= mid * (1 + pct))))


def run_trades():
    OUT = "/tmp/vc"; os.makedirs(OUT, exist_ok=True)
    rows = [r for r in csv.DictReader(open("research/replay/v2_trades.csv")) if r["kind"] != "nofill"]
    for r in rows:
        r["t"] = int(r["t"]); r["px"] = float(r["px"])
    V = [Gate(), Mexc(), Bitget(), Okx(), Hl()]

    def venue(v):
        t0 = time.time(); names = v.instruments(); res = {"meta": v.meta, "trades": {}, "fund": {}, "book": {}}
        lim = NOW - getattr(v, "fund_days", 10 ** 4) * DAY
        todo = [r for r in rows if r["t"] * HS >= lim]
        picked = {}                                                     # sym -> назва на біржі (після перевірки ціною)
        for r in todo:
            s, t = r["sym"], r["t"]; a, b = (t - 2) * HS, (t + 80) * HS
            cs = [v.name(c) for c in cands(s) if v.name(c) in names]
            if s in picked:
                cs = [picked[s]] + [c for c in cs if c != picked[s]]
            got = None
            for n in cs:
                c = v.candles(n, a, b)
                k = match(c, t * HS, r["px"])
                if k is not None:
                    got = (n, c, k); picked[s] = n; break
                if c == [] and isinstance(v, Hl):                         # старі угоди: свічок Hyperliquid уже нема — лише фандинг, без перевірки ціною
                    got = (n, [], None); break
            if not got:
                continue
            n, c, k = got; e = {"n": n, "k": k, "c": c}
            if hasattr(v, "funding"):
                e["f"] = v.funding(n, t * HS, (t + 80) * HS)
            res["trades"]["%s|%d" % (s, t)] = e
        if hasattr(v, "funding_all"):
            need = {}
            for key, e in res["trades"].items():
                need[e["n"]] = min(need.get(e["n"], 10 ** 12), int(key.split("|")[1]) * HS - DAY)
            for n, oldest in need.items():
                res["fund"][n] = v.funding_all(n, max(oldest, lim))
        recent = sorted({r["sym"] for r in rows if r["t"] * HS >= NOW - 60 * DAY})
        for s in recent:
            n = picked.get(s) or next((v.name(c) for c in cands(s) if v.name(c) in names), None)
            if n:
                d = depth(v.book(n), 0.01)
                if d:
                    res["book"][s] = {"n": n, "d1": d}
        res["sec"] = round(time.time() - t0)
        with gzip.open("%s/%s.json.gz" % (OUT, v.key), "wt") as f:
            json.dump(res, f, separators=(",", ":"))
        LOG[v.key] = {"listed": len(names), "trades_in_window": len(todo), "matched": len(res["trades"]), "fund_coins": len(res["fund"]), "books": len(res["book"]), "sec": res["sec"]}
        print(v.key, LOG[v.key], flush=True)

    with ThreadPoolExecutor(len(V)) as ex:
        list(ex.map(venue, V))
    json.dump(LOG, open(OUT + "/_log.json", "w"), indent=1)


def run_gate():
    """Swift version: OI only around candidate hours; checkpoint every 100 contracts; stops at the time budget."""
    OUT = "/tmp/vg"; os.makedirs(OUT, exist_ok=True)
    g = Gate(); Gate.pace = Pacer(float(os.environ.get("GATE_GAP", "0.055"))); names = sorted(g.instruments()); a = NOW - g.fund_days * DAY; b = NOW
    budget = time.time() + 60 * float(os.environ.get("GATE_MIN", "200"))
    res = {"meta": g.meta, "coins": {}}; n_c = 0

    def cand_hours(c, f):
        cl = {x[0]: x for x in c}; fs = sorted(f); j = 0; last = None; out = []
        for t in sorted(cl):
            while j < len(fs) and fs[j][0] <= t + HS:
                last = fs[j][1]; j += 1
            p24 = cl.get(t - 24 * HS)
            if last is None or not (-0.0015 <= last <= -0.0005) or not p24 or cl[t][4] < p24[4]:
                continue
            qv = sum((cl[q][5] or 0) for q in range(t - 23 * HS, t + HS, HS) if q in cl)
            if qv >= 3e6:
                out.append(t)
        return out

    def one(n):
        if time.time() > budget:
            return n, None
        c = g.candles(n, max(a - 2 * DAY, NOW - g.candle_h * HS), b)
        if not c:
            return n, {"c": [], "f": []}
        f = g.funding(n, a, b)
        e = {"c": c, "f": f or []}
        hrs = cand_hours(c, f or []) if f else []
        if hrs:
            S = {}; covered = -1
            for t in hrs:
                if t + HS <= covered:
                    continue
                st = max(a, t + HS - 26 * HS)
                for x in g.stats(n, st, min(b, st + 99 * HS)):
                    S[x[0]] = x
                covered = st + 99 * HS
            e["s"] = sorted(S.values())
        return n, e

    def dump():
        with gzip.open(OUT + "/gate.json.gz", "wt") as fh:
            json.dump(res, fh, separators=(",", ":"))
        LOG["gate_all"] = {"contracts": len(names), "done": len(res["coins"]), "with_stats": sum(1 for e in res["coins"].values() if "s" in e),
                           "with_candles": sum(1 for e in res["coins"].values() if e["c"]), "min": round((time.time() - NOW) / 60)}
        json.dump(LOG, open(OUT + "/_log.json", "w"), indent=1)

    with ThreadPoolExecutor(int(os.environ.get("GATE_THREADS", "8"))) as ex:
        for n, e in ex.map(one, names):
            if e is None:
                continue
            res["coins"][n] = e; n_c += 1
            if n_c % 100 == 0:
                dump(); print(n_c, "of", len(names), LOG["gate_all"], flush=True)
    dump(); print(LOG, flush=True)


if __name__ == "__main__":
    (run_gate if sys.argv[1:2] == ["gate"] else run_trades)()
