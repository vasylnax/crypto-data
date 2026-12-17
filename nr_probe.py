"""Проба 3: від чого залежить обмеження швидкості NodeReal на eth_getLogs — від ширини вікна, розміру відповіді чи частоти.
Без повторів: рахуємо відмови й друкуємо їхній текст (без ключа)."""
import json, os, time, urllib.error, urllib.request

KEY = (os.environ.get("NODEREAL_KEY") or "").strip()
if "/" in KEY:
    KEY = [p for p in KEY.rstrip("/").split("/") if p][-1]
URL = "https://bsc-mainnet.nodereal.io/v1/" + KEY
TR = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"


def once(method, params, timeout=120):
    t = time.time()
    try:
        req = urllib.request.Request(URL, json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode(), {"Content-Type": "application/json", "User-Agent": "Mozilla/5.0 crypto-data"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read(); hd = {k: v for k, v in r.headers.items() if any(x in k.lower() for x in ("rate", "limit", "cu", "retry", "quota"))}
        d = json.loads(raw)
        if d.get("error"):
            return None, str(d["error"])[:170], time.time() - t, len(raw), hd
        return d.get("result"), "", time.time() - t, len(raw), hd
    except urllib.error.HTTPError as e:
        hd = {k: v for k, v in e.headers.items() if any(x in k.lower() for x in ("rate", "limit", "cu", "retry", "quota"))}
        return None, "HTTP %d %s" % (e.code, e.read()[:170].decode("utf-8", "replace")), time.time() - t, 0, hd
    except Exception as e:  # noqa: BLE001
        return None, repr(e)[:120].replace(KEY, "***"), time.time() - t, 0, {}


def series(name, addr, base, span, gap, n=8):
    ok = 0; errs = {}; tt = 0; lg = 0; hd = {}
    for i in range(n):
        t0 = time.time(); f = base + i * span
        r, e, dt, nb, h = once("eth_getLogs", [{"address": addr, "topics": [TR], "fromBlock": hex(f), "toBlock": hex(f + span - 1)}]); hd = h or hd
        if r is not None:
            ok += 1; lg += len(r)
        else:
            errs[e[:110]] = errs.get(e[:110], 0) + 1
        tt += dt; time.sleep(max(0.0, gap - (time.time() - t0)))
    print("%-34s вікно %6d, пауза %4.1f с: успішних %d із %d, записів %d, сер. час %.2f с; відмови %s %s" % (name, span, gap, ok, n, lg, tt / n, errs or "немає", hd or ""), flush=True)
    return ok


if __name__ == "__main__":
    G = {g["s"]: g for g in json.load(open("research/replay/gr_tokens.json")) if g["chain"] == "bsc-mainnet"}
    one = G["ACEUSDT"]["addr"]; many = [g["addr"] for g in list(G.values())[:14]]; cake = G["CAKEUSDT"]["addr"]
    r, e, dt, nb, hd = once("eth_blockNumber", []); head = int(r, 16); print("голова", head, "заголовки:", hd)
    time.sleep(20)
    base = 20_000_000
    for span in (2_000, 5_000, 10_000, 20_000, 49_999):
        for gap in (0.5, 2.0, 6.0):
            series("одна адреса, порожньо", one, base, span, gap); base += 9 * span; time.sleep(15)
    for span in (5_000, 49_999):
        series("14 адрес, порожньо", many, base, span, 2.0); base += 9 * span; time.sleep(15)
    # щільна монета: розмір відповіді
    for span in (500, 2_000, 8_000):
        series("CAKE, щільно", cake, 69_000_000, span, 2.0, n=6); time.sleep(15)
    # свіжі блоки проти старих
    series("одна адреса, свіжі блоки", one, head - 3_000_000, 49_999, 2.0); time.sleep(15)
    # пачка: 20 дешевих викликів поспіль без паузи
    ok = 0; errs = {}
    for i in range(40):
        r, e, dt, nb, hd = once("eth_blockNumber", [])
        if r is not None:
            ok += 1
        else:
            errs[e[:110]] = errs.get(e[:110], 0) + 1
    print("eth_blockNumber 40 поспіль: успішних %d; відмови %s" % (ok, errs or "немає"))
