"""Тести агента без мережі й без ключа:  python3 agent/test_agent.py"""
import json, os, sys, tempfile, time
T = tempfile.mkdtemp(); os.environ.update(BOT_STATE_DIR=T, CLAUDE_KEY="test", TG_TOKEN="", TG_CHAT="", COLLECT_DIR=T)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import agent as A

msgs = []; A.tg = lambda m: msgs.append(m)
now = A.now()
# ---- межі, які модель не може обійти
n = A.normalize({"action": "short", "stop_pct": 50, "tp_pct": 0.5, "max_hold_min": 99999, "confidence": 0.9, "reason": "x"}, False)
assert n["action"] == "short" and n["stop_pct"] == 12.0 and n["tp_pct"] == 2.0 and n["max_hold_min"] == 4320, n
assert A.normalize({"action": "short", "stop_pct": 5, "tp_pct": 8, "confidence": 0.5, "reason": ""}, False)["action"] == "skip"      # низька впевненість
assert A.normalize({"action": "long", "confidence": 0.9, "reason": ""}, False)["action"] == "skip"                                  # без стопа входу немає
assert A.normalize({"action": "BUY EVERYTHING", "confidence": 1}, False)["action"] == "skip"
assert A.normalize({"action": "short", "confidence": 0.9, "stop_pct": 5, "tp_pct": 5}, True)["action"] == "hold"                     # з позицією лише hold/close
assert A.normalize({"action": "skip", "confidence": 0.3, "recheck_min": 1, "reason": ""}, False)["recheck_min"] == 3
# ---- паперові позиції: стоп першим, тейк, час
mk = lambda **k: dict(dict(s="X", side=-1, entry=1.0, t_open=now, t_last=now, stop_pct=6.0, tp_pct=4.0, hold_min=30), **k)
c = lambda rows: [(now + i * 60_000, h, l, cl) for i, (h, l, cl) in enumerate(rows, 1)]
r = A.paper_step(mk(), c([(1.01, 0.99, 1.0), (1.07, 0.95, 1.0)]), now); assert r["why"] == "стоп" and abs(r["pnl_pct"] - (-6 - 0.3 - 0.25)) < 1e-6, r
r = A.paper_step(mk(), c([(1.01, 0.99, 1.0), (1.02, 0.955, 0.96)]), now); assert r["why"] == "тейк" and abs(r["pnl_pct"] - 3.75) < 1e-6, r
r = A.paper_step(mk(), c([(1.01, 0.99, 0.98)] * 31), now); assert r["why"] == "час" and abs(r["pnl_pct"] - 1.75) < 1e-6, r
assert A.paper_step(mk(), c([(1.01, 0.99, 0.98)] * 5), now) is None
r = A.paper_step(mk(side=1), c([(1.05, 0.99, 1.04)]), now); assert r["why"] == "тейк", r                                             # лонг
r = A.paper_step(mk(side=1), c([(1.01, 0.93, 0.95)]), now); assert r["why"] == "стоп", r
# ---- події: рухи ринку, сигнали бота, оголошення
A._INFO.update(t=time.time(), d={"AAAUSDT": {"status": "TRADING"}, "BBBUSDT": {"status": "TRADING"}, "CCCUSDT": {"status": "TRADING"}, "MOVRUSDT": {"status": "TRADING"}})
tick = [dict(symbol="AAAUSDT", lastPrice="0.6", highPrice="1.0", lowPrice="0.55", quoteVolume="9e6", priceChangePercent="-35"),
        dict(symbol="BBBUSDT", lastPrice="1.5", highPrice="1.55", lowPrice="1.0", quoteVolume="9e6", priceChangePercent="45"),
        dict(symbol="CCCUSDT", lastPrice="1.0", highPrice="1.02", lowPrice="0.99", quoteVolume="9e9", priceChangePercent="1"),
        dict(symbol="ZZZUSDT", lastPrice="0.1", highPrice="1.0", lowPrice="0.1", quoteVolume="9e6", priceChangePercent="-90")]
st = A.load_state(); ev = A.ev_movers(st, tick)
assert sorted((e["s"], e["note"][:5]) for e in ev) == [("AAAUSDT", "обвал"), ("BBBUSDT", "памп:")], ev
assert A.ev_movers(st, tick) == []                                                                                                   # повторно не будить 90 хв
open(A.SIGNALS, "w").write(json.dumps({"t": A.now() + 5, "s": "AAAUSDT", "tags": ["S1b"], "f": -0.08, "oi24": 0.4, "oiusd": 5e6, "taken": True}) + "\n")
ev = A.ev_signals(st); assert len(ev) == 1 and "S1b" in ev[0]["note"] and "поставив" in ev[0]["note"]; assert A.ev_signals(st) == []
arts = lambda titles: (lambda url, params, timeout=0: {"data": {"catalogs": [{"articles": [{"id": abs(hash(t)) % 10**8, "title": t, "releaseDate": A.now()} for t in titles]}]}})
assert A.ev_news(st, arts(["Binance Will Delist OLD"])) == [] and st["news_init"]                                                   # перший запуск лише запам'ятовує
ev = A.ev_news(st, arts(["Binance Futures Will Delist USDⓈ-M MOVR Perpetual Contract"]))
assert [e["s"] for e in ev] == ["MOVRUSDT", "MOVRUSDT"][:len(ev)] and ev and "делістинг" in ev[0]["note"], ev
# ---- повний прохід події з підставною моделлю і даними
kl = lambda n, px=1.0: [[A.now() - (n - i) * 60_000, str(px), str(px * 1.01), str(px * 0.99), str(px), "0", A.now() - (n - i) * 60_000 + 59_999, "50000"] for i in range(n)]
def fake_pub(path, **p):
    if path == "/fapi/v1/klines": return kl(p.get("limit", 10))
    if path == "/fapi/v1/ticker/24hr": return dict(lastPrice="1.0", highPrice="1.4", lowPrice="0.9", quoteVolume="2e7", priceChangePercent="-20")
    if path.startswith("/futures/data/"): return [{"sumOpenInterestValue": "5e6", "longShortRatio": "1.5", "buySellRatio": "0.9"}] * p["limit"]
    if path == "/fapi/v1/premiumIndex": return {"lastFundingRate": "-0.0008", "nextFundingTime": A.now() + 600_000}
    if path == "/fapi/v1/fundingRate": return [{"fundingRate": "-0.0005"}] * 6
    if path == "/fapi/v1/depth": return {"bids": [["0.999", "1000"], ["0.97", "5000"]], "asks": [["1.001", "800"], ["1.04", "9000"]]}
    raise AssertionError(path)
A.pub = fake_pub; seen = {}
def fake_ask(text, playbook, model=None, version=None):
    seen["text"] = text; return seen["dec"], {"input_tokens": 4000, "output_tokens": 200}
A.ask = fake_ask
st = A.load_state(); st["news"] = [{"t": 0, "title": "Binance Will Delist AAA", "cat": "делістинг"}]
seen["dec"] = {"action": "short", "stop_pct": 6, "tp_pct": 8, "max_hold_min": 45, "confidence": 0.7, "reason": "натовп заходить у лонг, OI росте"}
A.handle(st, {"kind": "mover", "s": "AAAUSDT", "note": "обвал: -40% від максимуму доби"}, "пам'ятка")
assert len(st["pos"]) == 1 and st["pos"][0]["side"] == -1 and st["pos"][0]["entry"] == 1.0 and "ШОРТ AAAUSDT" in msgs[-1], (st["pos"], msgs[-1:])
for part in ("ПОДІЯ: обвал", "НАТОВП", "ТОП-ТРЕЙДЕРИ", "СТАКАН", "СВІЧКИ 1 хв", "Binance Will Delist AAA", "ФАНДИНГ"):
    assert part in seen["text"], part
A.handle(st, {"kind": "mover", "s": "AAAUSDT", "note": "ще раз"}, ""); assert len(st["pos"]) == 1                                    # друга позиція в тій самій монеті не відкривається
seen["dec"] = {"action": "close", "confidence": 0.6, "reason": "маса вийшла"}
A.handle(st, {"kind": "position", "s": "AAAUSDT", "note": "планова перевірка"}, ""); assert not st["pos"] and "закрито" in msgs[-1]
seen["dec"] = {"action": "short", "stop_pct": 6, "tp_pct": 8, "max_hold_min": 45, "confidence": 0.9, "reason": "знову"}
A.handle(st, {"kind": "mover", "s": "AAAUSDT", "note": "одразу після закриття"}, ""); assert not st["pos"]                            # перерва 30 хв після угоди
seen["dec"] = {"action": "skip", "confidence": 0.4, "recheck_min": 10, "reason": "рано"}
A.handle(st, {"kind": "mover", "s": "BBBUSDT", "note": "памп"}, ""); assert st["wake"] and st["wake"][0]["n"] == 1
st["wake"][0]["t"] = 0; ev = A.ev_wake(st); assert ev[0]["kind"] == "recheck" and ev[0]["n"] == 1 and not st["wake"]
A.MAX_CALLS = 0; n0 = len(A.rows()); A.handle(st, {"kind": "mover", "s": "CCCUSDT", "note": "x"}, ""); assert len(A.rows()) == n0   # денний ліміт викликів
rs = A.rows(); assert {r["type"] for r in rs} == {"decision", "close"} and all("t" in r for r in rs)
json.loads(json.dumps(st)); print("агент: усі тести пройдено (%d записів у журналі)" % len(rs))
