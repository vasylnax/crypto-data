"""Оцінка v2 — ваги з перевірки на історії (рік, ~107 монет, грудень 2026).
Головне: режим BTC. Спот-покупки й натовп у шорті історично НЕ давали переваги — показуються, але не рахуються."""
import json

def load(p):
    try:
        return json.load(open(p))
    except Exception:  # noqa: BLE001
        return {}

a90 = {r["s"][:-4]: r for r in load("data/accum90_scan.json").get("rows", [])}
a30 = {r["s"][:-4]: r for r in load("data/accum30_scan.json").get("rows", [])}
fut = {}
for p in ("data/smart_scan.json", "data/smart90_scan.json"):
    fut.update(load(p).get("fut", {}))
btc = load("data/bt/BTCUSDT.json").get("spot", [])
bc = [x[4] for x in btc]
regime_up = bool(bc) and bc[-1] > sum(bc[-50:]) / 50
btc30 = bc[-1] / bc[-31] - 1 if len(bc) > 31 else 0
print("РЕЖИМ BTC:", "ВГОРУ (лонги на альтах працювали в ~47% випадків)" if regime_up else
      "ВНИЗ (лонги на альтах працювали лише в ~26-32% випадків)", "| BTC 30д %+.0f%%" % (btc30 * 100))
rows = []
for b, f in fut.items():
    r = a90.get(b) or a30.get(b)
    if not r:
        continue
    ds = r["days"]
    px = ds[-1]["c"]
    lo90 = min(x["l"] for x in ds[-90:]); hi20 = max(x["h"] for x in ds[-21:-1]) if len(ds) > 21 else 1e9
    ret30 = px / ds[-31]["c"] - 1 if len(ds) > 31 else 0
    tp = [float(x["longShortRatio"]) for x in (f.get("top_pos_1h") or [])]
    if len(tp) < 49:
        continue
    d_tp = tp[-1] - tp[-49]
    fund = float((f.get("premium") or {}).get("lastFundingRate") or 0) * 100
    sc, why = 0, []
    near_lo = px / lo90 - 1
    if near_lo < 0.15 and ret30 > -0.2: sc += 2; why.append("база біля дна")
    if ret30 < -0.2: sc -= 2; why.append("падає")
    if near_lo > 0.6: sc -= 2; why.append("вже відскочила")
    if tp[-1] > 1.5 and d_tp > -0.1: sc += 2; why.append("топи в лонгу")
    if d_tp < -0.4: sc -= 3; why.append("топи виходять")
    if fund >= 0: sc += 1
    if px > hi20: sc += 1; why.append("пробій 20д хаю")
    net30 = sum(x["net"] for x in ds[-30:]) / max(sum(x["qv"] for x in ds[-30:]), 1)
    rows.append((sc, b, round(px, 6), round(near_lo * 100), round(ret30 * 100), round(tp[-1], 2), round(d_tp, 2), round(fund, 4), round(net30 * 100, 1), ", ".join(why)))
rows.sort(reverse=True)
print("бал | монета | ціна | від 90д лою % | 30д % | топи | Δтопи 48г | фандинг | спот нетто 30д % обсягу (інфо) | чому")
for x in rows:
    print(x)
