"""Перевірка логіки бота на підставному брокері (без біржі): python3 bot/test_bot.py"""
import os, tempfile, json
os.environ["BOT_STATE_DIR"] = tempfile.mkdtemp(); os.environ["CAPITAL"] = "200"; os.environ["MAX_POS"] = "4"; os.environ["DAILY_LOSS"] = "6"
import bot as B

class Fake:
    def __init__(self): self.px = {}; self.orders = {}; self.pos = {}; self.prot = {}; self.net = {}; self.n = 0; self.fail_protect = False; self.log = []
    def check(self): pass
    def prepare(self, s): self.log.append(("prepare", s))
    def limit_sell(self, s, qty, price, cid): self.n += 1; self.orders[self.n] = dict(s=s, qty=float(qty), price=float(price), status="NEW", filled=0.0); return self.n
    def order(self, s, oid):
        o = self.orders[oid]
        if o["status"] == "NEW" and self.px[s] >= o["price"]:
            o["status"] = "FILLED"; o["filled"] = o["qty"]; self.pos[s] = (-o["qty"], o["price"])
        return {"status": o["status"], "filled": o["filled"], "avg": o["price"]}
    def cancel(self, s, oid): self.orders[oid]["status"] = "CANCELED"
    def position(self, s):
        amt, e = self.pos.get(s, (0.0, 0.0))
        if amt and s in self.prot:
            st, tp = self.prot[s].get("STOP_MARKET"), self.prot[s].get("TAKE_PROFIT_MARKET")
            hit = st if st and self.px[s] >= st else tp if tp and self.px[s] <= tp else None
            if hit: self.net[s] = (e - hit) * abs(amt); self.pos[s] = (0.0, 0.0); return 0.0, 0.0
        return amt, e
    def protect(self, s, kind, trig):
        if self.fail_protect: raise B.ApiError(-2021, "Order would immediately trigger.")
        self.prot.setdefault(s, {})[kind] = float(trig)
    def cancel_protect(self, s): self.prot.pop(s, None)
    def market_close(self, s, qty): amt, e = self.pos[s]; self.net[s] = (e - self.px[s]) * abs(amt); self.pos[s] = (0.0, 0.0)
    def net_usd(self, s, since): return self.net.get(s, 0.0)
    def balance(self): return 200.0, 200.0

def sig(s, px, tags=("S8",)): return dict(s=s, tags=list(tags), px=px, tick="0.0001", step="1", min_notional=5, f=0.0)
REG = {"btc_up": False, "breadth": 0.0, "shorts_on": True}
msgs = []
def mk():
    f = Fake(); st = {}; b = B.Bot(None, f, st, msgs.append); return f, st, b

# 1) сигнал -> лімітка +2% -> виконання -> стоп і тейк -> тейк
f, st, b = mk(); f.px["AAAUSDT"] = 1.0
b.on_signals([sig("AAAUSDT", 1.0)], REG)
q = st["pending"][0]; assert abs(q["price"] - 1.02) < 1e-9 and q["qty"] == 49 and abs(q["usd"] - 49.98) < 0.01, q
b.tick(); assert st["pending"] and not st["open"]                      # ціна нижче лімітки — чекає
f.px["AAAUSDT"] = 1.03; b.tick(); p = st["open"][0]
assert p["protected"] and abs(p["stop"] - (1.02 * 1.08 + 0.0001)) < 2e-4 and abs(p["tp"] - 1.02 * 0.88) < 2e-4, p
f.px["AAAUSDT"] = 0.89; b.tick()
assert not st["open"] and st["day_pnl"] > 0 and "AAAUSDT" not in f.prot
rec = json.loads(open(B.TRADES).read().strip().splitlines()[-1]); assert rec["net_pct"] > 11, rec
# пауза 24 години на монету
b.on_signals([sig("AAAUSDT", 0.9)], REG); assert not st["pending"]
# 2) лімітка не виконалась за 6 годин -> скасована
f, st, b = mk(); f.px["BBBUSDT"] = 2.0
b.on_signals([sig("BBBUSDT", 2.0)], REG); st["pending"][0]["t_sig"] -= 7 * 3600_000; b.tick()
assert not st["pending"] and f.orders[1]["status"] == "CANCELED"
# 3) стоп -> збиток -> денний ліміт зупиняє нові входи
f, st, b = mk(); f.px.update(CCCUSDT=1.0, DDDUSDT=1.0, EEEUSDT=1.0)
b.on_signals([sig("CCCUSDT", 1.0), sig("DDDUSDT", 1.0)], REG); f.px.update(CCCUSDT=1.03, DDDUSDT=1.03); b.tick(); assert len(st["open"]) == 2
f.px.update(CCCUSDT=1.2, DDDUSDT=1.2); b.tick(); assert not st["open"] and st["day_pnl"] < -6, st["day_pnl"]
b.on_signals([sig("EEEUSDT", 1.0)], REG); assert not st["pending"], "денний ліміт має блокувати"
# 4) вихід по часу
f, st, b = mk(); f.px["FFFUSDT"] = 1.0
b.on_signals([sig("FFFUSDT", 1.0)], REG); f.px["FFFUSDT"] = 1.03; b.tick(); st["open"][0]["t_open"] -= 73 * 3600_000
f.px["FFFUSDT"] = 1.0; b.tick(); b.tick(); assert not st["open"]
assert json.loads(open(B.TRADES).read().strip().splitlines()[-1])["reason"] == "час"
# 5) захист не став -> позицію закрито по ринку, без захисту не лишається
f, st, b = mk(); f.px["GGGUSDT"] = 1.0; f.fail_protect = True
b.on_signals([sig("GGGUSDT", 1.0)], REG); f.px["GGGUSDT"] = 1.03; b.tick(); assert f.pos["GGGUSDT"][0] == 0.0
b.tick(); assert not st["open"]
# 6) ліміти: не більше MAX_POS і не більше CAPITAL; чужа позиція не чіпається; режим «шорти вимкнено»
f, st, b = mk()
for i in range(8): f.px["X%dUSDT" % i] = 1.0
f.pos["X0USDT"] = (-5.0, 1.0)
b.on_signals([sig("X%dUSDT" % i, 1.0) for i in range(8)], REG)
assert len(st["pending"]) == 4 and "X0USDT" not in [x["s"] for x in st["pending"]] and sum(x["usd"] for x in st["pending"]) <= 200
f, st, b = mk(); f.px["HHHUSDT"] = 1.0; b.on_signals([sig("HHHUSDT", 1.0)], dict(REG, shorts_on=False)); assert not st["pending"]
# 7) пауза
f, st, b = mk(); f.px["IIIUSDT"] = 1.0; st["paused"] = True; b.on_signals([sig("IIIUSDT", 1.0)], REG); assert not st["pending"]
# 8) замалий розмір для біржі -> пропуск
f, st, b = mk(); f.px["JJJUSDT"] = 1.0; g = sig("JJJUSDT", 1.0); g["min_notional"] = 100; b.on_signals([g], REG); assert not st["pending"]
print("усі перевірки пройдено;", len(msgs), "повідомлень, приклад:", msgs[1])

# 9) скан на підставних даних: одна монета з сетапом S8, одна звичайна
class FakeApi:
    def pub(self, path, **p):
        t = B.now(); H = 3600_000
        if path == "/fapi/v1/exchangeInfo":
            mk = lambda s, u="COIN": {"symbol": s, "status": "TRADING", "contractType": "PERPETUAL", "quoteAsset": "USDT", "underlyingType": u,
                                      "filters": [{"filterType": "PRICE_FILTER", "tickSize": "0.0001"}, {"filterType": "LOT_SIZE", "stepSize": "1"}, {"filterType": "MIN_NOTIONAL", "notional": "5"}]}
            return {"symbols": [mk("BTCUSDT"), mk("PUMPUSDT"), mk("FLATUSDT"), mk("STOCKUSDT", "TRADFI")]}
        if path == "/fapi/v1/ticker/24hr":
            return [{"symbol": s, "quoteVolume": "9000000", "lastPrice": px, "priceChangePercent": ch} for s, px, ch in (("BTCUSDT", "100", "0"), ("PUMPUSDT", "1.5", "3"), ("FLATUSDT", "1", "0"), ("STOCKUSDT", "5", "40"))]
        if path == "/fapi/v1/premiumIndex":
            return [{"symbol": "PUMPUSDT", "lastFundingRate": "0.00001"}, {"symbol": "FLATUSDT", "lastFundingRate": "0.0001"}]
        if path == "/fapi/v1/klines" and p["interval"] == "1d":
            base = {"BTCUSDT": 100, "PUMPUSDT": 1.0, "FLATUSDT": 1.0}[p["symbol"]]
            rows = [[t - (91 - i) * 24 * H, base, base * 1.01, base * 0.99, base, 0, t - (90 - i) * 24 * H - 1] for i in range(91)]
            if p["symbol"] == "PUMPUSDT": rows[-1][4] = 1.5; rows[-1][2] = 1.6
            return rows
        if path == "/fapi/v1/klines":
            return [[t - (200 - i) * H, 1, 1, 1, (1.0 if i < 150 else 1.5), 0, t - (199 - i) * H - 1] for i in range(200)]
        if path == "/futures/data/openInterestHist":
            return [{"sumOpenInterest": "1000"} for _ in range(30)]
        if path == "/fapi/v1/fundingRate":
            return [{"fundingTime": t - (30 - i) * 4 * H, "fundingRate": ("-0.0008" if i == 25 else "0.00002")} for i in range(30)]
        raise AssertionError(path)
sigs, regime = B.scan(FakeApi())
assert [g["s"] for g in sigs] == ["PUMPUSDT"] and sigs[0]["tags"] == ["S8"] and abs(sigs[0]["px"] - 1.5) < 1e-9, sigs
assert regime["shorts_on"] and regime["universe"] == 2, regime
print("скан на підставних даних: ок", sigs[0]["tags"], regime)
