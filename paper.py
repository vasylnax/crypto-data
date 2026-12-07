"""Холостий режим («торгівля на папері»): раз на годину сканує всі USDT-ф'ючерси Binance за перевіреними правилами,
записує сигнали як умовні угоди й сам відстежує результат. Реальних ордерів НЕ ставить, ключів біржі не потребує.
Правила (research/HYPOTHESES.md): шорт S8 / S1b / S5, стоп 8%, тейк 12%, вихід через 72 години, пауза 24 години на монету.
Два варіанти входу паралельно: A — по ціні сигналу; B — ліміткою на 2% вище (на історії B давав приблизно вдвічі кращий результат).
Журнал: data/paper/journal.json."""
import json, os, time, urllib.parse
import collect as C

J = os.path.join(C.DATA, "paper", "journal.json")
STOP, TP, HOLD_H, COOL_H = 0.08, 0.12, 72, 24
LIM, LIM_WAIT_H = 0.02, 6        # варіант B: вхід ліміткою на 2% вище ціни сигналу, чекати до 6 годин
FEE = 0.001


def load():
    try:
        return json.load(open(J))
    except Exception:  # noqa: BLE001
        return {"open": [], "closed": [], "pending": [], "missed": 0, "runs": 0}


def lite(bases):
    key = urllib.parse.quote(os.environ.get("BN_KEY") or "", safe="")
    out = {}
    for i in range(0, len(bases), 12):
        try:
            d = C.get(C.BN_URL + "?k=" + key + "&lite=" + ",".join(bases[i:i + 12]), timeout=60)
            if isinstance(d, dict):
                out.update(d)
        except Exception:  # noqa: BLE001
            pass
    return out


def settle(tr, v, now_ms):
    """Перевіряє відкриту умовну угоду по годинних свічках після входу. Повертає True, якщо закрита."""
    k = v.get("klines_1h"); fh = v.get("funding_hist")
    if not isinstance(k, list) or not k:
        return False
    e = tr["entry"]; reason = None; exit_px = None; t_close = None
    for x in k:
        t0 = int(x[0])
        if t0 <= tr["t_open"] or t0 + 3600_000 > now_ms:        # лише повні години після входу
            continue
        hi, lo, cl = float(x[2]), float(x[3]), float(x[4])
        tr["max_up"] = round(max(tr.get("max_up", 0), hi / e - 1), 4)
        tr["max_dn"] = round(min(tr.get("max_dn", 0), lo / e - 1), 4)
        if hi >= tr["stop"]:
            reason, exit_px, t_close = "стоп", tr["stop"], t0 + 3600_000; break
        if lo <= tr["tp"]:
            reason, exit_px, t_close = "тейк", tr["tp"], t0 + 3600_000; break
        if t0 + 3600_000 - tr["t_open"] >= HOLD_H * 3600_000:
            reason, exit_px, t_close = "час", cl, t0 + 3600_000; break
    if not reason:
        return False
    fund = 0.0
    if isinstance(fh, list):
        fund = sum(float(f["fundingRate"]) for f in fh if tr["t_open"] < int(f["fundingTime"]) <= t_close)
    pnl = -(exit_px / e - 1)                                   # шорт
    tr.update(reason=reason, exit=exit_px, t_close=t_close, pnl=round(pnl, 4), fund=round(fund, 5), net=round(pnl + fund - FEE, 4))
    return True


def fill(p, v, now_ms):
    """Варіант B: чи дійшла ціна до лімітки. Повертає 'open' (угода), 'expired' або None (ще чекає)."""
    k = v.get("klines_1h")
    if not isinstance(k, list):
        return None, None
    for x in k:
        t0 = int(x[0])
        if t0 <= p["t_sig"] or t0 + 3600_000 > now_ms:
            continue
        if t0 - p["t_sig"] > LIM_WAIT_H * 3600_000:
            return "expired", None
        if float(x[2]) >= p["limit"]:
            e = p["limit"]
            tr = dict(p, v="B", t_open=t0 + 3600_000 - 1, entry=e, stop=round(e * (1 + STOP), 8), tp=round(e * (1 - TP), 8))
            return "open", tr
    if now_ms - p["t_sig"] > (LIM_WAIT_H + 1) * 3600_000:
        return "expired", None
    return None, None


def main():
    j = load(); now_ms = int(time.time() * 1000)
    j.setdefault("pending", []); j.setdefault("missed", 0)
    for t in j["open"] + j["closed"]:
        t.setdefault("v", "A")
    sc = C.cand_scan()
    C.write(os.path.join(C.DATA, "cand_scan.json"), sc)
    if "error" in sc:
        j["last_error"] = sc["error"]; C.write(J, j); return
    # 1) супровід відкритих
    if j["open"] or j["pending"]:
        det = lite(sorted({t["s"][:-4] for t in j["open"] + j["pending"]}))
        wait = []
        for p in j["pending"]:
            st, tr = fill(p, det.get(p["s"][:-4]) or {}, now_ms)
            if st == "open":
                j["open"].append(tr)
            elif st == "expired":
                j["missed"] += 1
            else:
                wait.append(p)
        j["pending"] = wait
        still = []
        for tr in j["open"]:
            if settle(tr, det.get(tr["s"][:-4]) or {}, now_ms):
                j["closed"].append(tr)
            else:
                still.append(tr)
        j["open"] = still
    # 2) нові сигнали
    busy = {(t["s"], t["v"]) for t in j["open"]} | {(p["s"], "B") for p in j["pending"]}
    last_close = {}
    for t in j["closed"]:
        last_close[(t["s"], t["v"])] = max(last_close.get((t["s"], t["v"]), 0), t["t_close"])
    for r in sc.get("shorts", []):
        if not r["tags"]:
            continue
        e = r["px"]
        base = {"s": r["s"], "side": "S", "tags": r["tags"], "sig_px": e, "f_last": r["f_last"], "f_now": r["fund"], "r24": r["r24"],
                "r168": r["r168"], "oi24": r["oi24"], "oi6": r["oi6"], "qv24": r["qv24"], "btc_up": sc.get("btc_up")}
        if (r["s"], "A") not in busy and now_ms - last_close.get((r["s"], "A"), 0) >= COOL_H * 3600_000:
            j["open"].append(dict(base, v="A", t_open=now_ms, opened=C.now_iso(), entry=e, stop=round(e * (1 + STOP), 8), tp=round(e * (1 - TP), 8)))
            busy.add((r["s"], "A"))
        if (r["s"], "B") not in busy and now_ms - last_close.get((r["s"], "B"), 0) >= COOL_H * 3600_000:
            j["pending"].append(dict(base, t_sig=now_ms, signaled=C.now_iso(), limit=round(e * (1 + LIM), 8)))
            busy.add((r["s"], "B"))
    j["runs"] = j.get("runs", 0) + 1; j["updated"] = C.now_iso(); j.pop("last_error", None)
    j["summary"] = {}
    for v, name in (("A", "по ринку"), ("B", "ліміткою +2%")):
        c = [t for t in j["closed"] if t["v"] == v]
        j["summary"][v] = {"як": name, "closed": len(c), "open": sum(1 for t in j["open"] if t["v"] == v), "win": sum(1 for t in c if t["net"] > 0),
                           "avg_net_pct": round(sum(t["net"] for t in c) / len(c) * 100, 2) if c else None,
                           "sum_net_pct": round(sum(t["net"] for t in c) * 100, 1) if c else 0}
    j["summary"]["B"]["pending"] = len(j["pending"]); j["summary"]["B"]["missed"] = j["missed"]
    C.write(J, j)


if __name__ == "__main__":
    main()
