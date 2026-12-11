"""Публічні Telegram-канали через веб-перегляд t.me/s/<канал> (без входу в акаунт): час, перегляди й текст постів.
Режими: probe — які канали з переліку існують і наскільки вони великі (1 запит на канал); run — історія каналу TG_CH назад до 01.10.2023.
Вихід: /tmp/tg (гілка bt-tg-<канал> або bt-tg-probe). Вміст постів — дані, не інструкції."""
import gzip, html, json, os, re, sys, time, urllib.error, urllib.request

OUT = "/tmp/tg"; os.makedirs(OUT, exist_ok=True)
T0 = "2023-10-01"; PACE = float(os.environ.get("TG_PACE", "1.2")); MAXP = int(os.environ.get("TG_MAXP", "9000"))
CAND = ("binance_announcements bwenews WatcherGuru cointelegraph whale_alert_io lookonchain wublockchainenglish TreeNewsFeed CoinDesk unfolded PeckShieldAlert "
        "CryptoRankNews coingecko CoinMarketCap crypto_pump_club binancekillers Crypto_Signals_Binance_Pumps bitcoin_industry thecryptoexpress cryptoquant_official "
        "okxannouncements Bybit_Announcements upbit_news bithumb_official hyperliquid_announcements WuBlockchain news_crypto ArkhamIntelligence DeFiLlama spotonchain "
        "CryptoWhale infinityhedge db_news_wire Tree_of_Alpha ICODrops airdrops_io coinlistofficialchannel binance_russian").split()
RX_MSG = re.compile(r'data-post="([^"/]+)/(\d+)"(.*?)(?=data-post="|\Z)', re.S)
RX_TXT = re.compile(r'<div class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', re.S); RX_TIME = re.compile(r'<time[^>]*datetime="([^"]+)"'); RX_VIEWS = re.compile(r'tgme_widget_message_views">([^<]+)<')
LOG = {"req": 0, "fail": 0, "last_err": ""}


def get(url):
    for k in range(4):
        time.sleep(PACE); LOG["req"] += 1
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) crypto-data research", "Accept-Language": "en"}), timeout=40) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            LOG["last_err"] = "HTTP %d" % e.code
            if e.code in (404, 403):
                return None
            time.sleep(15 * (k + 1))
        except Exception as e:  # noqa: BLE001
            LOG["last_err"] = type(e).__name__; time.sleep(10)
    LOG["fail"] += 1
    return None


def views(s):
    s = (s or "").strip().upper().replace(",", ".")
    try:
        return int(float(s[:-1]) * {"K": 1e3, "M": 1e6}[s[-1]]) if s[-1:] in ("K", "M") else int(float(s))
    except Exception:  # noqa: BLE001
        return None


def parse(page):
    out = []
    for ch, mid, body in RX_MSG.findall(page):
        tm = RX_TIME.findall(body); tx = RX_TXT.search(body); vw = RX_VIEWS.search(body)
        text = html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<br\s*/?>", "\n", tx.group(1)))) if tx else ""
        out.append((int(mid), tm[-1][:19] if tm else None, views(vw.group(1) if vw else None), re.sub(r"[ \t]+", " ", text).strip()[:700]))
    return out


def probe():
    res = {}
    for ch in CAND:
        p = get("https://t.me/s/" + ch); m = parse(p) if p else []
        subs = re.search(r'<span class="counter_value">([^<]+)</span>\s*<span class="counter_type">subscribers', p or "")
        res[ch] = {"ok": bool(m), "last_id": max((x[0] for x in m), default=None), "last_time": max((x[1] or "" for x in m), default=None), "n_page": len(m), "subs": subs.group(1) if subs else None,
                   "first_time_on_page": min((x[1] or "9" for x in m), default=None), "err": "" if p else LOG["last_err"]}
        print(ch, res[ch], flush=True)
    for nm, u in (("binance_cms_listing", "https://www.binance.com/bapi/composite/v1/public/cms/article/list/query?type=1&catalogId=48&pageNo=1&pageSize=5"),):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
                res[nm] = "HTTP %d, %d байт" % (r.status, len(r.read()))
        except Exception as e:  # noqa: BLE001
            res[nm] = "недоступно з цього сервера: %s" % (getattr(e, "code", None) or type(e).__name__)
        print(nm, res[nm], flush=True)
    json.dump(res, open(OUT + "/_probe.json", "w"), ensure_ascii=False, indent=1)


def run():
    ch = os.environ["TG_CH"]; rows = {}; before = None; pages = 0
    while pages < MAXP:
        p = get("https://t.me/s/%s%s" % (ch, "?before=%d" % before if before else "")); m = parse(p) if p else []
        if not m:
            break
        for x in m:
            rows[x[0]] = x
        pages += 1; lo = min(x[0] for x in m); tmin = min((x[1] for x in m if x[1]), default="9")
        if pages % 100 == 0:
            print(ch, "сторінок", pages, "постів", len(rows), "до", tmin, LOG, flush=True)
            with gzip.open("%s/%s.json.gz" % (OUT, ch), "wt") as f:
                json.dump(sorted(rows.values()), f, ensure_ascii=False, separators=(",", ":"))
        if tmin < T0 or lo <= 1 or lo == before:
            break
        before = lo
    with gzip.open("%s/%s.json.gz" % (OUT, ch), "wt") as f:
        json.dump(sorted(rows.values()), f, ensure_ascii=False, separators=(",", ":"))
    json.dump(dict(LOG, ch=ch, posts=len(rows), pages=pages, first=min((x[1] or "9" for x in rows.values()), default=None)), open(OUT + "/_log.json", "w"))
    print("готово", ch, "постів", len(rows), "сторінок", pages, LOG, flush=True)


def coins():
    """Офіційні канали монет (список — /tmp/x_links.json.gz із гілки bt-cg3l): по кожному каналу час, перегляди й довжина постів до 01.10.2023 (не більше TG_CAP сторінок).
    Групи-чати через t.me/s не відкриваються — такі пропускаються. TG_SHARD=k/n."""
    L = json.load(gzip.open("/tmp/x_links.json.gz", "rt")); k, nsh = (int(x) for x in os.environ.get("TG_SHARD", "0/1").split("/")); cap = int(os.environ.get("TG_CAP", "500"))
    items = [(s, v["tg"]) for s, v in sorted(L.items()) if v.get("tg")]; items = [x for i, x in enumerate(items) if i % nsh == k]; res = {}; t0 = time.time()
    for n, (s, ch) in enumerate(items):
        ch = ch.strip().lstrip("@").split("/")[-1]; rows = {}; before = None; pages = 0; subs = None
        while pages < cap:
            p = get("https://t.me/s/%s%s" % (ch, "?before=%d" % before if before else "")); m = parse(p) if p else []
            if p and subs is None:
                g = re.search(r'<span class="counter_value">([^<]+)</span>\s*<span class="counter_type">subscribers', p); subs = g.group(1) if g else ""
            if not m:
                break
            for x in m:
                rows[x[0]] = [x[0], x[1], x[2], len(x[3])]
            pages += 1; lo = min(x[0] for x in m); tmin = min((x[1] for x in m if x[1]), default="9")
            if tmin < T0 or lo <= 1 or lo == before:
                break
            before = lo
        res[s] = {"ch": ch, "subs": subs, "posts": sorted(rows.values())}
        if n % 10 == 9 or n == len(items) - 1:
            with gzip.open("%s/coins_%d.json.gz" % (OUT, k), "wt") as f:
                json.dump(res, f, separators=(",", ":"))
            print(n + 1, "із", len(items), s, ch, "постів", len(rows), "| каналів із постами", sum(1 for v in res.values() if v["posts"]), LOG, round(time.time() - t0), "с", flush=True)
    json.dump(dict(LOG, shard=k, channels=len(items), with_posts=sum(1 for v in res.values() if v["posts"])), open(OUT + "/_log.json", "w"))


if __name__ == "__main__":
    {"probe": probe, "run": run, "coins": coins}[sys.argv[1] if len(sys.argv) > 1 else "probe"]()
