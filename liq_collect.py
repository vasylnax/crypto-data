"""Сплески ліквідацій на ф'ючерсах Binance → хвилинні ціни після них. Ліквідації: безкоштовні дні Tardis.dev (1-ше число місяця, файл PERPETUALS).
Свічки: архів Binance (доба до, день події, доба після). Вихід /tmp/liq/events.npz, days.json, _log.json (гілка bt-liq). Гіпотези — research/HYPOTHESES.md."""
import csv, gzip, io, json, os, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
import numpy as np
from bth_collect import fetch, csv_rows, FUT

OUT = "/tmp/liq"; os.makedirs(OUT, exist_ok=True)
TARDIS = "https://datasets.tardis.dev/v1/binance-futures/liquidations/%04d/%02d/01/PERPETUALS.csv.gz"
TIERS = ((1, 150_000.0, 0.004), (0, 50_000.0, 0.001))          # 1 — подія як у сенсорі агента (основний тест); 0 — слабший поріг (описова частина)
MIN_USD, COOL, FWD = 50_000.0, 30, 240


def days():
    d = date(2021, 5, 1); out = []
    while d <= date(2026, 12, 1):
        out.append(d); d = date(d.year + (d.month == 12), d.month % 12 + 1, 1)
    return out


def liq_day(d):
    """{монета: (лонги$[1440], шорти$[1440])} за день; хвилина — від початку доби UTC. sell = ліквідували лонг, buy = ліквідували шорт."""
    raw = None
    for i in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(TARDIS % (d.year, d.month), headers={"User-Agent": "Mozilla/5.0 crypto-data"}), timeout=180) as r:
                raw = r.read(); break
        except Exception:  # noqa: BLE001
            time.sleep(3 + 3 * i)
    if not raw:
        return None
    t0 = (d.toordinal() - 719163) * 86400
    out = {}; n = 0
    for x in csv.DictReader(io.StringIO(gzip.decompress(raw).decode())):
        s = x["symbol"]
        if not s.endswith("USDT"):
            continue
        try:
            m = (int(x["timestamp"]) // 1_000_000 - t0) // 60; u = float(x["price"]) * float(x["amount"])
        except (ValueError, KeyError):
            continue
        if 0 <= m < 1440:
            a = out.setdefault(s, (np.zeros(1440), np.zeros(1440))); a[0 if x["side"] == "sell" else 1][m] += u; n += 1
    return out, n


def klines(s, d):
    """Хвилинні свічки монети за добу: масив [1440, 5] (open, high, low, close, обсяг $) або None."""
    a = np.full((1440, 5), np.nan); t0 = (d.toordinal() - 719163) * 1440; ok = 0
    for x in csv_rows(fetch("%s/daily/klines/%s/1m/%s-1m-%s.zip" % (FUT, s, s, d.isoformat()), tries=3)):
        try:
            ts = int(x[0]); ts = ts // 1000 if ts > 10 ** 14 else ts; m = ts // 60000 - t0
            if 0 <= m < 1440:
                a[m] = (float(x[1]), float(x[2]), float(x[3]), float(x[4]), float(x[7])); ok += 1
        except Exception:  # noqa: BLE001
            pass
    return a if ok > 1000 else None


def roll5(a):
    c = np.cumsum(np.concatenate([[0.0], a])); i = np.arange(1, 1441); return c[i] - c[np.maximum(i - 5, 0)]


def one_day(d, ex):
    r = liq_day(d)
    if not r:
        return [], {"day": d.isoformat(), "err": "tardis"}
    L, nrows = r; cand = [s for s, (lo, sh) in L.items() if roll5(lo + sh).max() >= MIN_USD]
    need = sorted(set(cand) | {"BTCUSDT"}); K = {}
    for (s, k), a in zip([(s, k) for s in need for k in (-1, 0, 1)], ex.map(lambda p: klines(p[0], d + timedelta(days=p[1])), [(s, k) for s in need for k in (-1, 0, 1)])):
        K[(s, k)] = a
    cat = lambda s: None if any(K[(s, k)] is None for k in (-1, 0, 1)) else np.concatenate([K[(s, k)] for k in (-1, 0, 1)])   # 4320 хв: доба до, день, доба після
    B = cat("BTCUSDT"); evs = []; miss = 0
    for s in cand:
        P = cat(s)
        if P is None:
            miss += 1; continue
        vol = float(np.nansum(P[:1440, 4])); lo, sh = L[s]; r5l, r5s = roll5(lo), roll5(sh); tot = r5l + r5s
        c15 = lambda a, m: float(a[max(m - 14, 0):m + 1].sum())
        for tier, usd, share in TIERS:
            last = -10 ** 9                                                       # пауза рахується окремо для кожного порогу
            for m in np.nonzero(tot >= max(usd, share * vol))[0]:
                m = int(m)
                if m - last < COOL:
                    continue
                last = m; i = 1440 + m; c = P[:, 3]
                if not np.isfinite(c[i]) or i + 1 + FWD > len(P):
                    continue
                pre = lambda k: float(c[i] / c[i - k] - 1) if np.isfinite(c[i - k]) and c[i - k] > 0 else np.nan
                f = P[i + 1:i + 1 + FWD, :4].astype(np.float32)                       # 240 хв від відкриття наступної хвилини
                hc = np.array([c[i + 60 * k] if i + 60 * k < len(c) else np.nan for k in range(1, 25)], dtype=np.float32)   # закриття через 1…24 год
                bc = np.array([B[i, 3]] + [B[i + 60 * k, 3] if i + 60 * k < len(B) else np.nan for k in (1, 4, 24)], dtype=np.float32) if B is not None else np.full(4, np.nan, dtype=np.float32)
                evs.append({"s": s, "tier": tier, "t": (d.toordinal() - 719163) * 1440 + m, "L": float(r5l[m]), "S": float(r5s[m]), "L15": c15(lo, m), "S15": c15(sh, m), "Lday": float(lo.sum()), "Sday": float(sh.sum()),
                            "vol": vol, "px": float(c[i]), "p5": pre(5), "p15": pre(15), "p60": pre(60), "hi24": float(np.nanmax(P[i - 1439:i + 1, 1])), "lo24": float(np.nanmin(P[i - 1439:i + 1, 2])), "f": f, "hc": hc, "bc": bc})
    return evs, {"day": d.isoformat(), "rows": nrows, "coins": len(L), "cand": len(cand), "no_klines": miss, "events": len(evs)}


if __name__ == "__main__":
    D = days(); only = os.environ.get("LIQ_DAYS"); D = D[-int(only):] if only else D
    E = []; log = []
    with ThreadPoolExecutor(16) as ex:
        for d in D:
            try:
                evs, info = one_day(d, ex)
            except Exception as e:  # noqa: BLE001
                evs, info = [], {"day": d.isoformat(), "err": "%s: %s" % (type(e).__name__, str(e)[:120])}
            E += evs; log.append(info); print(info, flush=True)
    if E:
        num = ("tier", "t", "L", "S", "L15", "S15", "Lday", "Sday", "vol", "px", "p5", "p15", "p60", "hi24", "lo24")
        np.savez_compressed(OUT + "/events.npz", s=np.array([e["s"] for e in E]), f=np.stack([e["f"] for e in E]), hc=np.stack([e["hc"] for e in E]), bc=np.stack([e["bc"] for e in E]),
                            **{k: np.array([e[k] for e in E], dtype=np.float64) for k in num})
    json.dump({"finished": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "days": len(D), "events": len(E), "log": log}, open(OUT + "/_log.json", "w"), indent=0)
