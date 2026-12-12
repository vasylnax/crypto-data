"""HOLD (research/HYPOTHESES.md 12.12.2026): знімки 100 найбільших власників токена на минулі дати (GoldRush / Covalent, token_holders_v2 з параметром date). Ключ — лише із секрету GOLDRUSH_KEY.
Список і дати: research/replay/gr_tokens.json (research/gr_tokens.py). Порядок: дати сигналів L1 → місячні знімки монет із сигналами L1 → місячні знімки решти.
Вихід /tmp/gr/gr.json.gz: {SYM: {"chain", "addr", "dec", "A": [адреси], "S": {"YYYY-MM-DD": {"b": блок, "ts": емісія, "n": власників усього, "h": [[номер адреси в A, залишок], ..]} або {"e": код помилки}}}}
Повторний запуск продовжує з того, що вже є у файлі. GR_LIMIT — скільки запитів зробити за запуск."""
import gzip, json, os, sys, time, urllib.request, urllib.error
from datetime import date, timedelta

K = os.environ.get("GOLDRUSH_KEY", "").strip(); OUT = "/tmp/gr"; FN = OUT + "/gr.json.gz"; LIMIT = int(os.environ.get("GR_LIMIT") or 40); T0 = time.time(); PAUSE = 0.55
END = date(2026, 12, 1); START = date(2023, 11, 1)


def months(d0):
    a = max(START, d0 - timedelta(days=31)); a = a if a.day == 1 else (a.replace(day=1) + timedelta(days=32)).replace(day=1); out = []
    while a <= END:
        out.append(a.isoformat()); a = (a + timedelta(days=32)).replace(day=1)
    return out


def get(chain, addr, d):
    url = "https://api.covalenthq.com/v1/%s/tokens/%s/token_holders_v2/?date=%s&page-size=100&page-number=0" % (chain, addr, d)
    for i in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"Authorization": "Bearer " + K, "User-Agent": "crypto-data"}), timeout=90) as r:
                return 200, json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")[:300]
            if e.code == 429:
                time.sleep(float(e.headers.get("Retry-After") or 3) + 1 + 2 * i); continue
            if e.code in (400, 404, 406, 501):
                return e.code, body
            if e.code in (401, 402, 403):
                return e.code, body
            time.sleep(3 + 4 * i)
        except Exception as e:  # noqa: BLE001
            last = repr(e)[:120]; time.sleep(3 + 4 * i)
    return 0, locals().get("last", "немає відповіді")


def save(R):
    os.makedirs(OUT, exist_ok=True)
    with gzip.open(FN + ".tmp", "wt") as f:
        json.dump(R, f, separators=(",", ":"))
    os.replace(FN + ".tmp", FN)


if __name__ == "__main__":
    print("secret:", "set" if K else "NOT SET", "| довжина %d, початок cqt_: %s, лише літери й цифри після нього: %s" % (len(K), K.startswith("cqt_"), K[4:].isalnum()) if K else "")
    if not K:
        sys.exit(0)
    for lab, u, hd in (("список мереж, Bearer", "https://api.covalenthq.com/v1/chains/", {"Authorization": "Bearer " + K}), ("список мереж, Basic", "https://api.covalenthq.com/v1/chains/", {"Authorization": "Basic " + __import__("base64").b64encode((K + ":").encode()).decode()}),
                       ("власники зараз, Bearer", "https://api.covalenthq.com/v1/eth-mainnet/tokens/0x6b175474e89094c44da98b954eedeac495271d0f/token_holders_v2/?page-size=100", {"Authorization": "Bearer " + K}),
                       ("api.goldrush.dev, Bearer", "https://api.goldrush.dev/v1/chains/", {"Authorization": "Bearer " + K}), ("api.covalenthq.com, ключ у параметрі", "https://api.covalenthq.com/v1/chains/?key=" + K, {}),
                       ("api.covalenthq.com, баланс адреси", "https://api.covalenthq.com/v1/eth-mainnet/address/0xd8dA6BF26964aF9D7eEd9e03E53415D37aA96045/balances_v2/", {"Authorization": "Bearer " + K})):
        try:                                                # діагностика: чи ключ працює взагалі (у лог — лише код і текст помилки)
            with urllib.request.urlopen(urllib.request.Request(u, headers={**hd, "User-Agent": "Mozilla/5.0 (crypto-data research; github.com/vasylnax/crypto-data)"}), timeout=60) as r:
                print("  діагностика %s: HTTP %d, %d байт" % (lab, r.status, len(r.read())))
        except urllib.error.HTTPError as e:
            print("  діагностика %s: HTTP %d %s" % (lab, e.code, e.read().decode("utf-8", "replace")[:160]))
        except Exception as e:  # noqa: BLE001
            print("  діагностика %s: %r" % (lab, e))
        time.sleep(1)
    TK = json.load(open("research/replay/gr_tokens.json")); R = json.load(gzip.open(FN, "rt")) if os.path.exists(FN) else {}
    tasks = []
    for t in TK:
        pr = 1 if t["extra"] else 2; tasks += [(0, t["s"], d) for d in t["extra"]] + [(pr, t["s"], d) for d in months(date.fromisoformat(t["d0"]))]
    by = {t["s"]: t for t in TK}; best = {}
    for pr, s, d in tasks:                                  # одна дата монети — один запит (найвища черговість)
        best[(s, d)] = min(pr, best.get((s, d), 9))
    tasks = sorted((pr, s, d) for (s, d), pr in best.items() if d not in (R.get(s) or {}).get("S", {}))
    print("у файлі вже знімків %d; лишилось запитів %d (дати сигналів %d, місячні з сигналами %d, решта %d); за цей запуск до %d" % (sum(len(v["S"]) for v in R.values()), len(tasks), *[sum(x[0] == k for x in tasks) for k in (0, 1, 2)], LIMIT))
    n = ok = empty = err = 0; shown = 0; stop = ""
    for pr, s, d in tasks:
        if n >= LIMIT or time.time() - T0 > 330 * 60:
            break
        t = by[s]; rec = R.setdefault(s, {"chain": t["chain"], "addr": t["addr"], "dec": None, "A": [], "S": {}}); code, x = get(t["chain"], t["addr"], d); n += 1; time.sleep(PAUSE)
        if code in (401, 402, 403):
            stop = "зупинка: HTTP %d — %s" % (code, str(x)[:200]); break
        if code != 200 or not isinstance(x, dict) or x.get("error"):
            err += 1; rec["S"][d] = {"e": code if code != 200 else str(x.get("error_message"))[:80]}
            if err <= 5:
                print("  помилка", s, t["chain"], d, code, str(x)[:200])
            continue
        dt = x.get("data") or {}; it = dt.get("items") or []; pg = dt.get("pagination") or {}
        if not it:
            empty += 1; rec["S"][d] = {"b": None, "ts": None, "n": pg.get("total_count") or 0, "h": []}; continue
        dec = it[0].get("contract_decimals") or 0; rec["dec"] = dec; ix = {a: i for i, a in enumerate(rec["A"])}; h = []
        for q in it:
            a = str(q.get("address")).lower()
            if a not in ix:
                ix[a] = len(rec["A"]); rec["A"].append(a)
            h.append([ix[a], float(q.get("balance") or 0) / 10 ** dec])
        ts = float(it[0].get("total_supply") or 0) / 10 ** dec; rec["S"][d] = {"b": it[0].get("block_height"), "ts": ts, "n": pg.get("total_count"), "h": h}; ok += 1
        if shown < 4:
            shown += 1; b = [v for _, v in h]
            print("  проба %s %s %s: адрес %d, власників усього %s, блок %s, за спаданням: %s, частки трьох найбільших: %s, є ще сторінки: %s" % (s, t["chain"], d, len(h), pg.get("total_count"), it[0].get("block_height"), all(b[i] >= b[i + 1] for i in range(len(b) - 1)), ["%.3f" % (v / ts) if ts else "?" for v in b[:3]], pg.get("has_more")))
        if n % 250 == 0:
            save(R); print("  запитів %d: знімків %d, порожніх %d, помилок %d, %.0f хв" % (n, ok, empty, err, (time.time() - T0) / 60), flush=True)
    save(R); left = len(tasks) - n
    print("готово: запитів %d, знімків %d, порожніх %d, помилок %d; у файлі знімків %d на %d монетах; лишилось %d; %s" % (n, ok, empty, err, sum(len(v["S"]) for v in R.values()), len(R), left, stop or "без зупинок"))
