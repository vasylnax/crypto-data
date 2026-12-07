"""Перекиди токенів: хто завозить на біржі (злив) і хто виводить (накопичення).
Без ключів: публічні RPC-вузли + відкриті мітки адрес бірж (brianleect/etherscan-labels)."""
import json
import time
import urllib.error
import urllib.parse
import urllib.request

UA = {"User-Agent": "Mozilla/5.0 crypto-data", "Content-Type": "application/json"}
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
RPCS = {
    "binance-smart-chain": ["https://bsc-rpc.publicnode.com", "https://bsc.drpc.org", "https://binance.llamarpc.com",
                            "https://bsc-dataseed.bnbchain.org"],
    "ethereum": ["https://ethereum-rpc.publicnode.com", "https://eth.drpc.org", "https://eth.llamarpc.com"],
    "base": ["https://base-rpc.publicnode.com", "https://base.drpc.org", "https://mainnet.base.org"],
}
LABEL_SRC = {
    "binance-smart-chain": "https://raw.githubusercontent.com/brianleect/etherscan-labels/main/data/bscscan/combined/combinedAllLabels.json",
    "ethereum": "https://raw.githubusercontent.com/brianleect/etherscan-labels/main/data/etherscan/combined/combinedAllLabels.json",
}
EXCH = ("binance", "mexc", "gate", "bybit", "okx", "okex", "kucoin", "bitget", "huobi", "htx", "coinbase", "kraken",
        "crypto.com", "bitmart", "lbank", "bingx", "bitfinex", "poloniex", "upbit", "bithumb", "bitstamp", "hotbit", "coinex",
        "xt.com", "whitebit", "ourbit", "bitrue", "probit", "ascendex", "phemex", "weex", "toobit", "blofin")


def _req(url, body=None, timeout=20):
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(url, data=data, headers=UA)
    with urllib.request.urlopen(r, timeout=timeout) as f:
        return json.loads(f.read().decode())


def rpc(url, method, params):
    try:
        d = _req(url, {"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
    except urllib.error.HTTPError as e:
        try:
            body = e.read().decode()[:160]
        except Exception:  # noqa: BLE001
            body = ""
        raise RuntimeError("HTTP %s %s" % (e.code, body)) from None
    if "error" in d:
        raise RuntimeError(str(d["error"])[:160])
    return d["result"]


def exchange_labels(chain):
    out = {}
    src = LABEL_SRC.get(chain)
    if not src:
        return out
    try:
        d = _req(src, timeout=60)
    except Exception:  # noqa: BLE001
        return out
    for addr, v in d.items():
        name = (v.get("name") or "")
        txt = (name + " " + " ".join(v.get("labels") or [])).lower()
        if "peg" in txt or "token" in txt and "exchange" not in txt:
            continue
        hit = next((x for x in EXCH if x in txt), None)
        if hit or "exchange" in (v.get("labels") or []):
            out[addr.lower()] = name or hit
    return out


_CG = {}


def _cg_list():
    if "list" not in _CG:
        _CG["list"] = _req("https://api.coingecko.com/api/v3/coins/list?include_platform=true", timeout=90)
    return _CG["list"]


def token_contracts(sym, price=None):
    """CoinGecko одним списком (без rate-limit): тикер -> кандидати -> вибір за ціною або капою."""
    cands = [c for c in _cg_list() if c.get("symbol", "").lower() == sym.lower()
             and any(k in RPCS and v for k, v in (c.get("platforms") or {}).items())]
    if not cands:
        return None
    mk = {}
    for _ in range(3):
        try:
            for m in _req("https://api.coingecko.com/api/v3/coins/markets?vs_currency=usd&ids=" + ",".join(c["id"] for c in cands[:50])):
                mk[m["id"]] = m
            break
        except Exception:  # noqa: BLE001
            time.sleep(20)
    def good(c):
        m = mk.get(c["id"]) or {}
        p = m.get("current_price")
        return (0 if (price and p and abs(p / price - 1) < 0.15) else 1, -(m.get("market_cap") or 0))
    c = sorted(cands, key=good)[0]
    m = mk.get(c["id"]) or {}
    plats = {k: v.lower() for k, v in (c.get("platforms") or {}).items() if v and k in RPCS}
    return {"id": c["id"], "price": m.get("current_price"), "mcap": m.get("market_cap"), "platforms": plats, "decimals": {}}


def token_decimals(url, addr):
    try:
        return int(rpc(url, "eth_call", [{"to": addr, "data": "0x313ce567"}, "latest"]), 16)
    except Exception:  # noqa: BLE001
        return 18


def pool_addresses(chain, token):
    try:
        d = _req("https://api.geckoterminal.com/api/v2/networks/" + GT_NET[chain] + "/tokens/" + token + "/pools?page=1")
        return {p["attributes"]["address"].lower() for p in d.get("data", [])}
    except Exception:  # noqa: BLE001
        return set()


ALCH = {"binance-smart-chain": "bnb-mainnet", "ethereum": "eth-mainnet", "base": "base-mainnet"}
DRPC = {"binance-smart-chain": "bsc", "ethereum": "ethereum", "base": "base"}


def rpc_list(chain):
    import os
    lst = list(RPCS[chain])
    k = os.environ.get("ALCHEMY_KEY")
    if k and chain in ALCH:
        lst.insert(0, "https://" + ALCH[chain] + ".g.alchemy.com/v2/" + k)
    d = (os.environ.get("DRPC_KEY") or "").strip()
    if "dkey=" in d:                      # вставили цілу адресу старого формату
        d = d.split("dkey=")[1].split("&")[0]
    elif "/" in d:                        # вставили адресу https://lb.drpc.live/<мережа>/<ключ>
        d = d.rstrip("/").rsplit("/", 1)[1]
    if d and chain in DRPC:
        # dRPC безкоштовно: getLogs лише до 100 блоків і жорсткий rate limit — тому лише запасний варіант
        lst.append("https://lb.drpc.live/" + DRPC[chain] + "/" + d)
    return lst


def _safe(url):
    """Адреса вузла без ключа — для виводу в дані."""
    for m in ("/v2/", "&dkey=", "drpc.live/"):
        if m in url:
            return url.split(m)[0] + m.rstrip("/=") + "/***"
    return url


def pick_rpc(chain):
    for u in rpc_list(chain):
        try:
            n = int(rpc(u, "eth_blockNumber", []), 16)
            return u, n
        except Exception:  # noqa: BLE001
            continue
    return None, None


def block_time(url, n):
    a = rpc(url, "eth_getBlockByNumber", [hex(n), False])
    b = rpc(url, "eth_getBlockByNumber", [hex(n - 20000), False])
    return (int(a["timestamp"], 16) - int(b["timestamp"], 16)) / 20000, int(a["timestamp"], 16)


def get_logs(url, token, start, end, errs, cap=150000):
    """Від свіжих блоків до старих; якщо логів забагато — обрізаємо найстаріші."""
    maxstep = 100 if "drpc" in url else 5000  # більші діапазони вузол інколи мовчки повертає порожніми
    logs, step, to = [], min(2000, maxstep), end
    while to >= start:
        frm = max(start, to - step + 1)
        try:
            part = rpc(url, "eth_getLogs", [{"address": token, "topics": [TRANSFER], "fromBlock": hex(frm), "toBlock": hex(to)}])
            logs += part
            to = frm - 1
            if len(part) < 2000 and step < maxstep:
                step = min(step * 2, maxstep)
        except Exception as e:  # noqa: BLE001
            if step > 200:
                step //= 4
                continue
            errs.append(str(e)[:120])
            to = frm - 1
        if len(logs) > cap:
            errs.append("забагато переказів, взято лише свіжу частину до блоку " + str(frm))
            break
    return logs


GT_NET = {"binance-smart-chain": "bsc", "ethereum": "eth", "base": "base"}


def hourly_prices(chain, token):
    """Погодинна ціна токена з найбільшого пулу на GeckoTerminal (для перерахунку в $ на момент переказу)."""
    try:
        net = GT_NET[chain]
        pools = _req("https://api.geckoterminal.com/api/v2/networks/" + net + "/tokens/" + token + "/pools?page=1")["data"]
        pool = pools[0]["attributes"]["address"]
        base = pools[0]["relationships"]["base_token"]["data"]["id"].split("_", 1)[1].lower()
        side = "base" if base == token.lower() else "quote"
        d = _req("https://api.geckoterminal.com/api/v2/networks/" + net + "/pools/" + pool +
                 "/ohlcv/hour?aggregate=1&limit=200&token=" + side)
        return {int(x[0]) // 3600 * 3600: float(x[4]) for x in d["data"]["attributes"]["ohlcv_list"]}
    except Exception:  # noqa: BLE001
        return {}


def flow(sym, hours=24, price=None, ago=0, cap=150000):
    out = {"symbol": sym, "hours": hours, "updated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    tok = token_contracts(sym, price)
    if not tok:
        out["error"] = "контракт не знайдено (немає на BSC/ETH/Base або CoinGecko не віддав)"
        return out
    out["token"] = {k: tok[k] for k in ("id", "price", "mcap", "platforms")}
    px = price or tok.get("price") or 0
    out["chains"] = {}
    for chain, addr in tok["platforms"].items():
        c, errs = {}, []
        url, head = pick_rpc(chain)
        if not url:
            out["chains"][chain] = {"error": "rpc недоступний"}
            continue
        try:
            bt, ts_head = block_time(url, head)
        except Exception as e:  # noqa: BLE001
            out["chains"][chain] = {"error": "block time: " + str(e)[:100]}
            continue
        end = head - int(ago * 3600 / bt)
        start = end - int(hours * 3600 / bt)
        logs = get_logs(url, addr.lower(), start, end, errs, cap=cap)
        dec = token_decimals(url, addr)
        labels = exchange_labels(chain)
        pools = pool_addresses(chain, addr)
        # біржові гаманці, яких немає у старому списку: «хаби», куди зносять монети багато різних адрес
        fan_in, fan_out = {}, {}
        for lg in logs:
            if len(lg.get("topics", [])) < 3:
                continue
            fr = "0x" + lg["topics"][1][-40:]; to = "0x" + lg["topics"][2][-40:]
            fan_in.setdefault(to, set()).add(fr); fan_out.setdefault(fr, set()).add(to)
        zero = "0x" + "0" * 40
        hubs = {}
        # кандидати: багато різних відправників і отримувачів, не пул, не торгує з пулами напряму
        cand = []
        for a_ in set(fan_in) | set(fan_out):
            if a_ in labels or a_ in pools or a_ == zero:
                continue
            snd, rcv = fan_in.get(a_, set()), fan_out.get(a_, set())
            if len(snd) + len(rcv) >= 20 and len(snd) >= 4 and len(rcv) >= 4 and not (snd & pools) and not (rcv & pools):
                cand.append((len(snd) + len(rcv), a_, len(snd), len(rcv)))
        for _, a_, ns, nr in sorted(cand, reverse=True)[:15]:
            try:   # біржові гарячі гаманці — звичайні адреси (EOA), а роутери/пули — контракти
                if rpc(url, "eth_getCode", [a_, "latest"]) not in ("0x", "0x0"):
                    continue
            except Exception:  # noqa: BLE001
                continue
            hubs[a_] = "CEX? hub " + a_[:8] + " (%d in/%d out)" % (ns, nr)
        labels = dict(labels); labels.update(hubs)
        hp = hourly_prices(chain, addr)
        by_ex, hourly, big, recv, send = {}, {}, [], {}, {}
        for lg in logs:
            if len(lg.get("topics", [])) < 3:
                continue
            fr = "0x" + lg["topics"][1][-40:]
            to = "0x" + lg["topics"][2][-40:]
            amt = int(lg["data"], 16) / 10 ** dec if lg.get("data") not in (None, "0x") else 0
            blk = int(lg["blockNumber"], 16)
            t = ts_head - (head - blk) * bt
            hk = int(t // 3600 * 3600)
            usd = amt * (hp.get(hk) or hp.get(hk - 3600) or px)
            lf, lt = labels.get(fr), labels.get(to)
            if lt and not lf:      # завіз на біржу
                e = by_ex.setdefault(lt, [0, 0]); e[0] += usd
                h = hourly.setdefault(hk, [0, 0]); h[0] += usd
            elif lf and not lt:    # вивід з біржі
                e = by_ex.setdefault(lf, [0, 0]); e[1] += usd
                h = hourly.setdefault(hk, [0, 0]); h[1] += usd
            recv[to] = recv.get(to, 0) + usd
            send[fr] = send.get(fr, 0) + usd
            if usd >= 5000:
                big.append([int(t), round(usd), fr, lf, to, lt, lg.get("transactionHash")])
        big.sort(key=lambda x: -x[1])
        net = {a: recv.get(a, 0) - send.get(a, 0) for a in set(recv) | set(send)}
        top_acc = sorted(((a, v) for a, v in net.items() if a not in labels and a != "0x" + "0" * 40), key=lambda x: -x[1])[:10]
        top_dist = sorted(((a, v) for a, v in net.items() if a not in labels and a != "0x" + "0" * 40), key=lambda x: x[1])[:10]
        c = {"hubs": list(hubs.values())[:10], "pools": len(pools), "rpc": _safe(url), "price_hours": len(hp), "first_ts": int(ts_head - (head - min((int(l["blockNumber"], 16) for l in logs), default=head)) * bt), "blocks": [start, head], "block_time": round(bt, 3), "transfers": len(logs),
             "labels_loaded": len(labels),
             "to_exch_usd": round(sum(v[0] for v in by_ex.values())), "from_exch_usd": round(sum(v[1] for v in by_ex.values())),
             "by_exchange": {k: [round(v[0]), round(v[1])] for k, v in sorted(by_ex.items(), key=lambda x: -(x[1][0] + x[1][1]))[:15]},
             "hourly": {str(k): [round(v[0]), round(v[1]), hp.get(k)] for k, v in sorted(hourly.items())},
             "price_h": {str(k): v for k, v in sorted(hp.items())},
             "big": big[:40], "top_accumulators": [[a, round(v)] for a, v in top_acc],
             "top_distributors": [[a, round(v)] for a, v in top_dist]}
        if errs:
            c["errors"] = errs[:5]
        out["chains"][chain] = c
    return out


# ---------- Ринковий сканер: великі завози/виводи на біржі по всіх токенах ----------
EXTRA = {"0xf89d7b9c864f589bbf53a82105107622b35eaa40": "Bybit: Hot Wallet",
         "0x0639556f03714a74a5feeaf5736a4a64ff70d206": "Bitget: Hot Wallet"}
SKIP_SYM = {"USDT", "USDC", "BUSD", "FDUSD", "DAI", "TUSD", "USD1", "USDE", "PYUSD", "WBNB", "BNB", "WETH", "ETH", "BTCB",
            "WBTC", "STETH", "WSTETH", "CBBTC", "EURC", "XAUT", "PAXG", "USDD", "LISUSD", "SLISBNB", "WBETH", "RLUSD", "USDS"}


def _pad(a):
    return "0x" + "0" * 24 + a[2:]


def _logs_topics(url, topics, start, end, errs, cap=120000, address=None):
    logs, step, to, fails = [], 4000, end, 0
    while to >= start:
        if time.time() - T_START > BUDGET:
            break
        frm = max(start, to - step + 1)
        try:
            q = {"topics": topics, "fromBlock": hex(frm), "toBlock": hex(to)}
            if address:
                q["address"] = address
            part = rpc(url, "eth_getLogs", [q])
            logs += part
            to = frm - 1
            if len(part) < 3000 and step < 16000:
                step *= 2
        except Exception as e:  # noqa: BLE001
            fails += 1
            if fails >= 4:          # вузол не приймає такий запит — кидаємо групу
                errs.append(str(e)[:120])
                break
            if step > 500:
                step //= 4
            continue
        if len(logs) > cap:
            errs.append("обрізано за обсягом")
            break
    return logs


def gt_tokens(net, addrs):
    out = {}
    for i in range(0, len(addrs), 30):
        part = addrs[i:i + 30]
        try:
            d = _req("https://api.geckoterminal.com/api/v2/networks/" + net + "/tokens/multi/" + ",".join(part))
            for t in d.get("data", []):
                a = t["attributes"]
                out[a["address"].lower()] = {"sym": a.get("symbol"), "name": a.get("name"), "dec": a.get("decimals"),
                                             "px": float(a.get("price_usd") or 0), "mcap": float(a.get("market_cap_usd") or 0),
                                             "fdv": float(a.get("fdv_usd") or 0), "vol24": float((a.get("volume_usd") or {}).get("h24") or 0)}
        except Exception:  # noqa: BLE001
            pass
        time.sleep(2.2)
    return out


def universe():
    """Контракти монет, які торгуються на ф'ючерсах Gate (≈ всі цікаві альти), з CoinGecko."""
    gt = _req("https://api.gateio.ws/api/v4/futures/usdt/tickers")
    syms = {x["contract"][:-5].lower() for x in gt if x["contract"].endswith("_USDT")}
    cl = _req("https://api.coingecko.com/api/v3/coins/list?include_platform=true", timeout=90)
    out = {c: set() for c in RPCS}
    for c in cl:
        if c.get("symbol", "").lower() in syms:
            for chain, addr in (c.get("platforms") or {}).items():
                if chain in out and addr and addr.startswith("0x") and len(addr) == 42:
                    out[chain].add(addr.lower())
    return {k: sorted(v) for k, v in out.items()}


BUDGET = 16 * 60
T_START = time.time()


def xflow(hours=3, chains=("binance-smart-chain", "ethereum")):
    global T_START
    T_START = time.time()
    res = {"hours": hours, "updated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "chains": {}}
    uni = universe()
    res["universe"] = {k: len(v) for k, v in uni.items()}
    for chain in chains:
        errs = []
        url, head = pick_rpc(chain)
        if not url:
            res["chains"][chain] = {"error": "rpc недоступний"}
            continue
        bt, ts_head = block_time(url, head)
        start = head - int(hours * 3600 / bt)
        labels = exchange_labels(chain)
        labels.update(EXTRA)
        MAJOR = ("binance", "okx", "okex", "bybit", "bitget", "gate", "kucoin", "mexc", "coinbase", "kraken", "huobi", "htx", "crypto.com")
        addrs = sorted(a for a, n in labels.items() if chain == "binance-smart-chain" or any(m in (n or "").lower() for m in MAJOR))
        agg = {}  # token -> [in_raw, out_raw, n_in, n_out, senders, receivers, big list]
        toks = uni.get(chain, [])
        EG, TG = 40, 100
        jobs = [(addrs[i:i + EG], toks[j:j + TG]) for i in range(0, len(addrs), EG) for j in range(0, len(toks), TG)]
        t0, done_jobs = time.time(), 0
        for ex_grp, tok_grp in jobs:
            if time.time() - T_START > BUDGET:
                errs.append("ліміт часу: оброблено %d/%d груп" % (done_jobs, len(jobs)))
                break
            done_jobs += 1
            grp = [_pad(a) for a in ex_grp]
            for direction, topics in (("in", [TRANSFER, None, grp]), ("out", [TRANSFER, grp, None])):
                for lg in _logs_topics(url, topics, start, head, errs, address=tok_grp):
                    if len(lg.get("topics", [])) < 3 or lg.get("data") in (None, "0x"):
                        continue
                    fr, to = "0x" + lg["topics"][1][-40:], "0x" + lg["topics"][2][-40:]
                    if fr in labels and to in labels:
                        continue  # перекладання між гаманцями біржі
                    tok = lg["address"].lower()
                    a = agg.setdefault(tok, [0, 0, 0, 0, set(), set(), []])
                    amt = int(lg["data"], 16)
                    t = int(ts_head - (head - int(lg["blockNumber"], 16)) * bt)
                    if direction == "in":
                        a[0] += amt; a[2] += 1; a[4].add(fr); a[6].append((amt, t, fr, labels[to], "in"))
                    else:
                        a[1] += amt; a[3] += 1; a[5].add(to); a[6].append((amt, t, to, labels[fr], "out"))
        top = sorted(agg, key=lambda k: -(agg[k][2] + agg[k][3]))[:240]
        meta = gt_tokens(GT_NET[chain], top)
        rows = []
        for tok in top:
            m = meta.get(tok)
            if not m or not m["px"] or (m["sym"] or "").upper() in SKIP_SYM:
                continue
            dec = int(m["dec"] or 18)
            a = agg[tok]
            k = m["px"] / 10 ** dec
            din, dout = a[0] * k, a[1] * k
            cap = m["mcap"] or m["fdv"]
            big = sorted(a[6], key=lambda x: -x[0])[:5]
            rows.append({"sym": m["sym"], "name": m["name"], "token": tok, "px": m["px"], "mcap": round(cap), "vol24": round(m["vol24"]),
                         "in_usd": round(din), "out_usd": round(dout), "net_in_usd": round(din - dout),
                         "n_in": a[2], "n_out": a[3], "senders": len(a[4]), "receivers": len(a[5]),
                         "net_pct_mcap": round((din - dout) / cap * 100, 3) if cap else None,
                         "big": [[round(x[0] * k), x[1], x[2], x[3], x[4]] for x in big]})
        rows.sort(key=lambda r: -abs(r["net_in_usd"]))
        res["chains"][chain] = {"rpc": _safe(url), "blocks": [start, head], "labels": len(addrs), "tokens_uni": len(toks), "jobs": [done_jobs, len(jobs)],
                                "secs": round(time.time() - t0), "tokens_seen": len(agg),
                                "rows": rows[:120], "errors": errs[:5]}
    return res


def wflow(symbols, hours=12):
    """Рейтинг перекидів по списку монет: де завозять на біржі (ризик зливу), де виводять (накопичення)."""
    res = {"hours": hours, "updated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "rows": [], "skipped": {}}
    t0 = time.time()
    for sym in symbols:
        if time.time() - t0 > 18 * 60:
            res["skipped"][sym] = "ліміт часу"
            continue
        try:
            f = flow(sym, hours)
        except Exception as e:  # noqa: BLE001
            res["skipped"][sym] = type(e).__name__ + ": " + str(e)[:80]
            continue
        if "error" in f:
            res["skipped"][sym] = f["error"]
            continue
        tin = tout = 0
        big, errs, n = [], [], 0
        for ch, c in f.get("chains", {}).items():
            if "error" in c:
                errs.append(ch + ": " + c["error"])
                continue
            tin += c["to_exch_usd"]; tout += c["from_exch_usd"]; n += c["transfers"]
            big += [[ch] + b for b in c.get("big", [])[:5]]
            rpcs = res.setdefault("rpc_used", {}); rpcs[ch] = c.get("rpc")
            errs += c.get("errors", [])
        mcap = (f.get("token") or {}).get("mcap") or 0
        res["rows"].append({"sym": sym, "mcap": mcap, "to_exch": tin, "from_exch": tout, "net_in": tin - tout,
                            "net_pct_mcap": round((tin - tout) / mcap * 100, 3) if mcap else None, "transfers": n,
                            "big": sorted(big, key=lambda x: -x[2])[:5], "errors": errs[:3]})
    res["rows"].sort(key=lambda r: -(r["net_pct_mcap"] or 0))
    return res


KNOWN_BSC = {  # відомі гарячі/холодні гаманці Binance (перевіряються балансом і поведінкою)
    "0x8894e0a0c962cb723c1976a4421c95949be2d4e3": "Binance Hot Wallet 6?",
    "0xf977814e90da44bfa03b6295a0616a897441acec": "Binance 8?",
    "0x5a52e96bacdabb82fd05763e25335261b270efcb": "Binance 28?",
    "0xe2fc31f816a9b94326492132018c3aecc4a93ae1": "Binance?",
    "0x3c783c21a0383057d128bae431894a5c19f9cf06": "Binance?",
    "0xdccf3b77da55107280bd850ea519df3705d1a75a": "Binance?",
    "0x01c952174c24e1210d26961d456a77a39e1f0bb0": "Binance?",
    "0x161ba15a5f335c9f06bb5bbb0a9ce14076fbb645": "Binance?",
    "0x29bdfbf7d27462a2d115748ace2bd71a2646946c": "Binance?",
    "0x73f5ebe90f27b46ea12e5795d16c4b408b19cc6f": "Binance?",
    "0xa180fe01b906a1be37be6c534a3300785b20d947": "Binance?",
}


def _balance(url, token, addr):
    try:
        return int(rpc(url, "eth_call", [{"to": token, "data": "0x70a08231" + "0" * 24 + addr[2:]}, "latest"]), 16)
    except Exception:  # noqa: BLE001
        return None


def hubs_report(sym, hours=24, chain="binance-smart-chain"):
    """Хто головні вузли переказів токена: кількість контрагентів, потоки, баланс, контракт чи ні."""
    tok = token_contracts(sym)
    if not tok or chain not in tok["platforms"]:
        return {"error": "немає контракту на " + chain}
    addr = tok["platforms"][chain]
    url, head = pick_rpc(chain)
    bt, ts_head = block_time(url, head)
    errs = []
    logs = get_logs(url, addr, head - int(hours * 3600 / bt), head, errs)
    dec = token_decimals(url, addr)
    px = tok.get("price") or 0
    pools = pool_addresses(chain, addr)
    labels = exchange_labels(chain); labels.update(KNOWN_BSC if chain == "binance-smart-chain" else {})
    st = {}
    for lg in logs:
        if len(lg.get("topics", [])) < 3 or lg.get("data") in (None, "0x"):
            continue
        fr = "0x" + lg["topics"][1][-40:]; to = "0x" + lg["topics"][2][-40:]
        usd = int(lg["data"], 16) / 10 ** dec * px
        a = st.setdefault(fr, {"in": 0, "out": 0, "n_in": 0, "n_out": 0, "cp": set()})
        a["out"] += usd; a["n_out"] += 1; a["cp"].add(to)
        b = st.setdefault(to, {"in": 0, "out": 0, "n_in": 0, "n_out": 0, "cp": set()})
        b["in"] += usd; b["n_in"] += 1; b["cp"].add(fr)
    zero = "0x" + "0" * 40
    cands = sorted((a for a in st if a != zero), key=lambda a: -len(st[a]["cp"]))[:20]
    for k in KNOWN_BSC if chain == "binance-smart-chain" else {}:
        if k not in cands:
            cands.append(k)
    rows = []
    for a in cands:
        s = st.get(a, {"in": 0, "out": 0, "n_in": 0, "n_out": 0, "cp": set()})
        bal = _balance(url, addr, a)
        try:
            code = rpc(url, "eth_getCode", [a, "latest"])
            is_c = code not in ("0x", "0x0")
        except Exception:  # noqa: BLE001
            is_c = None
        rows.append({"addr": a, "label": labels.get(a) or ("POOL" if a in pools else None), "contract": is_c,
                     "cp": len(s["cp"]), "n_in": s["n_in"], "n_out": s["n_out"], "in_usd": round(s["in"]), "out_usd": round(s["out"]),
                     "bal_usd": round(bal / 10 ** dec * px) if bal is not None else None,
                     "bal_pct_mcap": round(bal / 10 ** dec * px / tok["mcap"] * 100, 2) if bal and tok.get("mcap") else None})
    return {"sym": sym, "chain": chain, "token": addr, "price": px, "mcap": tok.get("mcap"), "transfers": len(logs),
            "hours": hours, "rows": rows, "errors": errs[:3], "updated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}


def trace(sym, address, hours=24, chain="ethereum"):
    """Куди адреса розіслала токен і що з ним роблять отримувачі (лежить, стейк/контракт, біржа, далі)."""
    tok = token_contracts(sym)
    addr = tok["platforms"][chain]
    url, head = pick_rpc(chain)
    bt, ts_head = block_time(url, head)
    start = head - int(hours * 3600 / bt)
    dec = token_decimals(url, addr)
    px = tok.get("price") or 0
    labels = exchange_labels(chain)
    errs = []
    a_pad = "0x" + "0" * 24 + address.lower()[2:]
    def logs_q(topics):
        out, step, to = [], 2000, head
        while to >= start:
            frm = max(start, to - step + 1)
            try:
                out += rpc(url, "eth_getLogs", [{"address": addr, "topics": topics, "fromBlock": hex(frm), "toBlock": hex(to)}])
                to = frm - 1
            except Exception as e:  # noqa: BLE001
                if step > 200:
                    step //= 4
                    continue
                errs.append(str(e)[:100]); to = frm - 1
        return out
    outs = logs_q([TRANSFER, a_pad])
    ins = logs_q([TRANSFER, None, a_pad])
    amt = lambda lg: int(lg["data"], 16) / 10 ** dec * px
    sent = {}
    for lg in outs:
        to = "0x" + lg["topics"][2][-40:]
        sent[to] = sent.get(to, 0) + amt(lg)
    recv = {}
    for lg in ins:
        fr = "0x" + lg["topics"][1][-40:]
        recv[fr] = recv.get(fr, 0) + amt(lg)
    rows = []
    for r, usd in sorted(sent.items(), key=lambda x: -x[1])[:15]:
        pad = "0x" + "0" * 24 + r[2:]
        nxt = logs_q([TRANSFER, pad])
        fwd = {}
        for lg in nxt:
            t2 = "0x" + lg["topics"][2][-40:]
            fwd[t2] = fwd.get(t2, 0) + amt(lg)
        try:
            is_c = rpc(url, "eth_getCode", [r, "latest"]) not in ("0x", "0x0")
        except Exception:  # noqa: BLE001
            is_c = None
        bal = _balance(url, addr, r)
        rows.append({"to": r, "label": labels.get(r), "contract": is_c, "got_usd": round(usd),
                     "bal_usd": round(bal / 10 ** dec * px) if bal is not None else None,
                     "forwarded_usd": round(sum(fwd.values())),
                     "forward_top": [[k, labels.get(k), round(v)] for k, v in sorted(fwd.items(), key=lambda x: -x[1])[:3]]})
    bal_self = _balance(url, addr, address.lower())
    return {"sym": sym, "address": address, "chain": chain, "hours": hours, "price": px,
            "self_bal_usd": round(bal_self / 10 ** dec * px) if bal_self is not None else None,
            "in_total": round(sum(recv.values())), "out_total": round(sum(sent.values())),
            "in_from": [[k, labels.get(k), round(v)] for k, v in sorted(recv.items(), key=lambda x: -x[1])[:8]],
            "rows": rows, "errors": errs[:3], "updated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
