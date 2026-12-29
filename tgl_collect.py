"""TGL (HYPOTHESES.md, 29.12.2026): час повідомлень публічних Telegram-каналів із сповіщеннями про лістинги (відкрита сторінка t.me/s/<канал>).
Запуск із GitHub Actions. Ключів не потребує. Вихід: /tmp/tgl/msgs.json.gz {канал: [[id, час ISO, початок тексту], ...]}."""
import gzip, html, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request

OUT = "/tmp/tgl"; os.makedirs(OUT, exist_ok=True)
H = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36", "Accept-Language": "en-US,en;q=0.9"}
CH = {"upbit_news": [None], "cryptolistingwebsocket": [None], "bot_fomo": ["Upbit", "업비트"], "TreeNewsFeed": ["UPBIT"]}
STOP_BEFORE = "2024-01-01"; MAX_PAGES = int(os.environ.get("TGL_PAGES", "700"))
P_MSG = re.compile(r'data-post="([^"/]+)/(\d+)"(.*?)(?=data-post="|\Z)', re.S)
P_TIME = re.compile(r'<time[^>]*datetime="([^"]+)"'); P_TEXT = re.compile(r'tgme_widget_message_text[^>]*>(.*?)</div>', re.S)


def get(u):
    for a in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=40) as r:
                return r.status, r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503):
                time.sleep(5 * (a + 1)); continue
            return e.code, ""
        except Exception:
            time.sleep(3 * (a + 1))
    return 0, ""


def crawl(ch, q):
    out = {}; before = None; pages = 0
    while pages < MAX_PAGES:
        u = "https://t.me/s/%s?" % ch + urllib.parse.urlencode({k: v for k, v in (("q", q), ("before", before)) if v})
        st, body = get(u); pages += 1
        if st != 200 or "tgme_widget_message" not in body:
            print(ch, q, "стоп: статус", st, "сторінка", pages, flush=True); break
        ids = []
        for m in P_MSG.finditer(body):
            if m.group(1).lower() != ch.lower():
                continue
            mid = int(m.group(2)); tm = P_TIME.findall(m.group(3)); tx = P_TEXT.search(m.group(3))
            if not tm:
                continue
            text = re.sub(r"<[^>]+>", " ", tx.group(1)) if tx else ""
            out[mid] = [mid, tm[-1], html.unescape(re.sub(r"\s+", " ", text)).strip()[:300]]; ids.append(mid)
        if not ids:
            break
        lo = min(ids)
        if out[lo][1][:10] < STOP_BEFORE or (before and lo >= before):
            break
        before = lo; time.sleep(0.4)
        if pages % 50 == 0:
            print(ch, q, "сторінок", pages, "повідомлень", len(out), "до", out[lo][1], flush=True)
    return out


def main():
    res = {}
    for ch, qs in CH.items():
        allm = {}
        for q in qs:
            allm.update(crawl(ch, q))
        res[ch] = [allm[k] for k in sorted(allm)]
        print(ch, "повідомлень", len(res[ch]), (res[ch][0][1], res[ch][-1][1]) if res[ch] else "", flush=True)
    if any(res.values()):
        json.dump(res, gzip.open(OUT + "/msgs.json.gz", "wt"), ensure_ascii=False)


if __name__ == "__main__":
    main()
