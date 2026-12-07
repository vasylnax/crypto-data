"""Фільтр v3 — тільки правила, що витримали широку перевірку (760 монет, ~3 роки, реальні угоди зі стопом, фандингом, комісією; 07.12.2026).
Це фільтр «куди не лізти» + один лонг-сетап. Вибору монети «яка вистрелить» перевірка не знайшла.
Запуск: python3 filter_v3.py [SYM ...]  (дані: data/accum90_scan.json, data/accum30_scan.json, data/short_scan.json, smart-скани, data/bt3/BTCUSDT)"""
import gzip, json, sys

def load(p):
    try:
        return json.load(gzip.open(p, "rt") if p.endswith(".gz") else open(p))
    except Exception:  # noqa: BLE001
        return {}

def verdict(px, lo90, hi20, ret7, fund, btc_up):
    """fund — % за один інтервал. Повертає (вердикт, [пояснення])."""
    from_lo = px / lo90 - 1
    why, block_long, block_short = [], False, False
    if ret7 > 0.30:
        block_long = block_short = True
        why.append("памп >30% за тиждень: далі в середньому на 6% гірша за ринок (31 міс. із 35), але шорт зі стопом теж виходить у нуль")
    if fund < -0.02:
        block_long = block_short = True
        why.append("фандинг мінусовий: монета падає сильніше за ринок (32 міс. із 35), але шорту це з'їдає фандинг; лонг «під сквіз» у мінус")
    if px > hi20 and from_lo > 0.60:
        block_long = True
        why.append("пробій далеко від дна (>60%): лонг у середньому -2.2%, плюсових 37%")
    if px > hi20 and from_lo < 0.40 and not block_long:
        if btc_up:
            return "ЛОНГ-СЕТАП", ["пробій 20-денного максимуму з бази (<40% від дна) при BTC вище MA50: +7.9% / +1.2% на угоду в двох періодах; найкраще, коли так пробиває багато монет одразу"]
        why.append("пробій із бази, але BTC нижче MA50: у такому режимі цей сетап -3.4% на угоду")
        block_long = True
    if block_long and block_short:
        return "НЕ ЧІПАТИ", why
    if block_long:
        return "НЕ ЛОНГ", why
    return "БЕЗ ПЕРЕВАГИ", why or ["жодне перевірене правило не спрацьовує: лонг альта в середньому -1.0% на угоду (плюсових 40%), шорт +0.6% (46%)"]

def main():
    want = {s.upper().replace("USDT", "") for s in sys.argv[1:]}
    btc = load("data/bt3/BTCUSDT.json.gz").get("fk", [])
    bc = [x[4] for x in btc]
    btc_up = bool(bc) and bc[-1] > sum(bc[-50:]) / 50
    print("BTC", "вище" if btc_up else "нижче", "MA50", "(%.0f проти %.0f)" % (bc[-1], sum(bc[-50:]) / 50) if bc else "")
    rows = {}
    for p in ("data/accum30_scan.json", "data/accum90_scan.json"):
        for r in load(p).get("rows", []):
            rows[r["s"][:-4]] = r
    fut = {}
    for p in ("data/smart_scan.json", "data/smart90_scan.json", "data/short_scan.json"):
        fut.update(load(p).get("fut", {}))
    for b, r in sorted(rows.items()):
        if want and b not in want:
            continue
        ds = r.get("days") or []
        if len(ds) < 30:
            continue
        px = ds[-1]["c"]; lo90 = min(x["l"] for x in ds[-90:]); hi20 = max(x["h"] for x in ds[-21:-1])
        ret7 = px / ds[-8]["c"] - 1
        f = fut.get(b) or {}
        fh = [float(x["fundingRate"]) * 100 for x in (f.get("funding_hist") or [])][-21:]
        fund = sum(fh) / len(fh) if fh else 0.0
        v, why = verdict(px, lo90, hi20, ret7, fund, btc_up)
        if want or v != "БЕЗ ПЕРЕВАГИ":
            print("%-8s %-12s ціна %.6g | від дна %+.0f%% | 7д %+.0f%% | фандинг %+.4f%s" % (b, v, px, (px / lo90 - 1) * 100, ret7 * 100, fund, "" if f else " (немає даних ф'ючерсів)"))
            for w in why:
                print("     -", w)

if __name__ == "__main__":
    main()
