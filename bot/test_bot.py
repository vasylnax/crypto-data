"""Перевірка логіки бота на підставному брокері (без біржі): python3 bot/test_bot.py"""
import os, tempfile, json, time
os.environ["BOT_STATE_DIR"] = tempfile.mkdtemp(); os.environ["CAPITAL"] = "200"; os.environ["MAX_POS"] = "4"; os.environ["DAILY_LOSS"] = "6"
import bot as B
B.upbit_get = lambda path, base=None: None            # тести в мережу не ходять
B.bithumb_get = lambda path: None

class Fake:
    def __init__(self): self.px = {}; self.orders = {}; self.pos = {}; self.prot = {}; self.net = {}; self.n = 0; self.fail_protect = False; self.log = []; self.done = set()
    def check(self): pass
    def prepare(self, s): self.log.append(("prepare", s))
    def limit_sell(self, s, qty, price, cid): self.n += 1; self.orders[self.n] = dict(s=s, qty=float(qty), price=float(price), status="NEW", filled=0.0); return self.n
    def order(self, s, oid):
        o = self.orders[oid]
        if o["status"] == "NEW" and self.px[s] >= o["price"]:
            o["status"] = "FILLED"; o["filled"] = o["qty"]; self.pos[s] = (self.pos.get(s, (0.0, 0.0))[0] - o["qty"], o["price"])
        return {"status": o["status"], "filled": o["filled"], "avg": o["price"]}
    def cancel(self, s, oid): self.orders[oid]["status"] = "CANCELED"
    def positions(self):
        out = {}
        for s, (amt, e) in list(self.pos.items()):
            pr = self.prot.get(s, {})
            for kind, (trig, qty, aid) in list(pr.items()):
                if (kind == "STOP_MARKET" and self.px[s] >= trig) or (kind == "TAKE_PROFIT_MARKET" and self.px[s] <= trig):
                    q = min(qty, abs(amt)); self.net[s] = self.net.get(s, 0) + (e - trig) * q; amt += q; self.pos[s] = (amt, e)
                    self.done.add(aid); del pr[kind]; break
            if amt: out[s] = amt
        return out
    def protect(self, s, kind, trig, qty):
        if self.fail_protect: raise B.ApiError(-2021, "Order would immediately trigger.")
        self.n += 1; self.prot.setdefault(s, {})[kind] = (float(trig), float(qty), self.n); return self.n
    def protect_state(self, s, ids):
        live = {v[2] for v in self.prot.get(s, {}).values()}
        if all(i in live for i in ids): return "open"
        return "done" if any(i in self.done for i in ids) else "lost"
    def cancel_protect(self, s, ids):
        pr = self.prot.get(s, {})
        for k in [k for k, v in pr.items() if v[2] in (ids or [])]: del pr[k]
    def market_close(self, s, qty):
        amt, e = self.pos[s]; q = min(float(qty), abs(amt)); self.net[s] = self.net.get(s, 0) + (e - self.px[s]) * q; self.pos[s] = (amt + q, e)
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
assert not st["open"] and st["day_pnl"] > 0 and not f.prot.get("AAAUSDT")
rec = json.loads(open(B.TRADES).read().strip().splitlines()[-1]); assert rec["net_pct"] > 11, rec
# пауза 24 години на монету
b.on_signals([sig("AAAUSDT", 0.9)], REG); assert not st["pending"]
# 2) лімітка не виконалась за 6 годин -> скасована
f, st, b = mk(); f.px["BBBUSDT"] = 2.0
b.on_signals([sig("BBBUSDT", 2.0)], REG); st["pending"][0]["t_sig"] -= 7 * 3600_000; b.tick()
assert not st["pending"] and f.orders[1]["status"] == "CANCELED"
# 2б) після перемикання на v2 лімітка старого сетапу (S8) знімається, а не наливається; лімітка S1b лишається
f, st, b = mk(); f.px.update(PPPUSDT=1.0, QQQUSDT=1.0)
b.on_signals([sig("PPPUSDT", 1.0), sig("QQQUSDT", 1.0, tags=("S1b",))], REG); assert len(st["pending"]) == 2
st["cfg"] = dict(B.V2); b.tick()                                                   # перший тік після /v2: ціна ще нижче ліміток
assert [q["s"] for q in st["pending"]] == ["QQQUSDT"] and f.orders[1]["status"] == "CANCELED", (st["pending"], f.orders)
f.px.update(PPPUSDT=1.03, QQQUSDT=1.03); b.tick(); assert [p["s"] for p in st["open"]] == ["QQQUSDT"] and "PPPUSDT" not in f.pos
assert any("Лімітку PPPUSDT знято" in m for m in msgs)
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
# 5б) спільний акаунт: ти вручну додав шорт у ту саму монету — бот закриває тільки свою кількість і знімає тільки свої ордери
f, st, b = mk(); f.px["MIXUSDT"] = 1.0
b.on_signals([sig("MIXUSDT", 1.0)], REG); f.px["MIXUSDT"] = 1.03; b.tick(); own = st["open"][0]["qty"]
f.pos["MIXUSDT"] = (f.pos["MIXUSDT"][0] - 100, 1.02); f.prot["MIXUSDT"]["MANUAL"] = (5.0, 100.0, 999)   # твої 100 монет і твій ордер
f.px["MIXUSDT"] = 0.89; b.tick()
assert not st["open"] and f.pos["MIXUSDT"][0] == -100 and "MANUAL" in f.prot["MIXUSDT"] and len(f.prot["MIXUSDT"]) == 1, (f.pos, f.prot)
# 5в) захисний ордер бота скасували вручну — бот ставить захист заново
f, st, b = mk(); f.px["LOSTUSDT"] = 1.0
b.on_signals([sig("LOSTUSDT", 1.0)], REG); f.px["LOSTUSDT"] = 1.03; b.tick(); del f.prot["LOSTUSDT"]["STOP_MARKET"]; b.tick()
assert st["open"] and set(f.prot["LOSTUSDT"]) == {"STOP_MARKET", "TAKE_PROFIT_MARKET"}, f.prot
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
            syms = [mk("BTCUSDT"), mk("PUMPUSDT"), mk("FLATUSDT"), mk("ROCKUSDT"), mk("STOCKUSDT", "TRADFI")]
            if DELIST: syms[3]["deliveryDate"] = t + 5 * 24 * H
            return {"symbols": syms}
        if path == "/fapi/v1/ticker/24hr":
            return [{"symbol": s, "quoteVolume": "9000000", "lastPrice": px, "priceChangePercent": ch} for s, px, ch in (("BTCUSDT", "100", "0"), ("PUMPUSDT", "1.5", "3"), ("FLATUSDT", "1", "0"), ("ROCKUSDT", "3", "2"), ("STOCKUSDT", "5", "40"))]
        if path == "/fapi/v1/premiumIndex":
            return [{"symbol": "PUMPUSDT", "lastFundingRate": "0.00001"}, {"symbol": "FLATUSDT", "lastFundingRate": "0.0001"}]
        if path == "/fapi/v1/klines" and p["interval"] == "1d":
            base = {"BTCUSDT": 100, "PUMPUSDT": 1.0, "FLATUSDT": 1.0, "ROCKUSDT": 3.0}[p["symbol"]]
            rows = [[t - (91 - i) * 24 * H, base, base * 1.01, base * 0.99, base, 0, t - (90 - i) * 24 * H - 1] for i in range(91)]
            if p["symbol"] == "PUMPUSDT": rows[-1][4] = 1.5; rows[-1][2] = 1.6
            if p["symbol"] == "ROCKUSDT": rows[5][3] = 1.0
            if p["symbol"] == "ROCKUSDT" and SERIAL: rows[61][2] = 6.5       # 30 днів тому: +100% за добу
            return rows
        if path == "/fapi/v1/klines":
            return [[t - (200 - i) * H, 1, 1, 1, (1.0 if i < 150 else 1.5), 0, t - (199 - i) * H - 1] for i in range(200)]
        if path == "/futures/data/openInterestHist":
            return [{"sumOpenInterest": str(1000 + (i * 10 if p["symbol"] == "ROCKUSDT" else 0))} for i in range(80)]
        if path == "/fapi/v1/fundingRate":
            return [{"fundingTime": t - (30 - i) * 4 * H, "fundingRate": ("-0.0008" if i == 25 else "0.00002")} for i in range(30)]
        if path == "/fapi/v1/depth":
            mid = {"PUMPUSDT": 1.5, "ROCKUSDT": 3.0}[p["symbol"]]; q = THICKQ.get(p["symbol"], 100)
            return {"bids": [[str(mid * (1 - 0.001 * i)), str(q * 2)] for i in range(1, 80)], "asks": [[str(mid * (1 + 0.001 * i)), str(q)] for i in range(1, 80)]}
        raise AssertionError(path)
THICKQ = {}; SERIAL = [1]; DELIST = []
B.spot_set = lambda: {"FLAT", "PUMP"}
sigs, regime = B.scan(FakeApi())
assert [g["s"] for g in sigs] == ["PUMPUSDT"] and sigs[0]["tags"] == ["S8"] and abs(sigs[0]["px"] - 1.5) < 1e-9, sigs
assert regime["shorts_on"] and regime["universe"] == 3, regime
assert [w["s"] for w in B.WATCH] == ["ROCKUSDT"] and B.WATCH[0]["kind"] == "A" and B.WATCH[0]["nospot"], B.WATCH
f, st, b = mk(); b.on_watch(); assert "ROCK" in msgs[-1] and st["watch"]; n0 = len(msgs); b.on_watch(); assert len(msgs) == n0   # повторно не пише
print(msgs[-1])
assert 0.45 < sigs[0]["imb2"] < 0.55 and sigs[0]["a5v"] is not None and sigs[0]["full5"], sigs[0]                 # перекіс стакана в журналі
assert B.WATCH[0]["a5v"] < B.THICK, B.WATCH
THICKQ["ROCKUSDT"] = 5000; B.scan(FakeApi()); assert B.WATCH == [], B.WATCH                              # товстий стакан: зі списку прибрано
THICKQ.clear(); B.scan(FakeApi()); assert [w["s"] for w in B.WATCH] == ["ROCKUSDT"]
assert B.WATCH[0]["serial"] == 30, B.WATCH; f, st, b = mk(); assert "🔁🅰 ROCK" in b.watch_text(B.WATCH) and "30 дн. тому" in b.watch_text(B.WATCH)
SERIAL.clear(); B.scan(FakeApi()); assert B.WATCH == [], B.WATCH                                         # несерійна: у список не потрапляє
SERIAL.append(1); B.scan(FakeApi())
DELIST.append(1); B.scan(FakeApi()); assert B.WATCH[0]["delist"] and "ДЕЛІСТИНГ" in b.watch_text(B.WATCH); DELIST.clear(); B.scan(FakeApi()); assert not B.WATCH[0]["delist"]
assert "fint" in sigs[0]
print("скан на підставних даних: ок", sigs[0]["tags"], regime)

# ---- паперовий облік
H = 3600_000; T = B.now() - 300 * H
mkc = lambda rows: [(T + i * H, h, l, c) for i, (h, l, c) in enumerate(rows, 1)]
it = dict(rule="SD", s="X", state="wait", level=0.95, t_sig=T, t_last=T)
r = B.paper_step(it, mkc([(1.0, 0.97, 0.98), (0.99, 0.94, 0.96), (1.0, 0.9, 0.95), (0.96, 0.85, 0.86)]), B.now())
assert r and r["reason"] == "стоп" and abs(r["pnl_pct"] - (-10.1)) < 1e-6 and r["entry"] == 0.95, r           # лімітка -5% -> стоп 10%
it = dict(rule="SD", s="X", state="wait", level=0.95, t_sig=T, t_last=T)
r = B.paper_step(it, mkc([(0.99, 0.94, 0.96), (1.5, 0.96, 1.5), (1.6, 1.3, 1.4), (1.45, 1.19, 1.2)]), B.now())
assert r and r["reason"] == "трейлінг" and abs(r["exit"] - 1.2) < 1e-9 and r["pnl_pct"] > 26, r                  # пік 1.6 -> вихід на -25% від піка
it = dict(rule="SB", s="X", state="wait", level=1.01, t_sig=T, t_last=T)
assert B.paper_step(it, mkc([(1.0, 0.9, 0.95)] * 26), B.now()) is None and it["state"] == "expired"             # пробою не було за 24 год
it = dict(rule="SB", s="X", state="wait", level=1.01, t_sig=T, t_last=T)
r = B.paper_step(it, mkc([(1.02, 0.99, 1.0)] + [(1.05, 0.95, 1.0)] * 170), B.now()); assert r and r["reason"] == "час", r
it = dict(rule="DL", s="X", state="open", entry=1.0, t_open=T, t_sig=T, t_last=T, peak=1.0, end=B.now() + 50 * H)
assert B.paper_step(it, mkc([(1.1, 0.7, 0.8)] * 5), B.now()) is None and it["state"] == "open"
r = B.paper_step(it, mkc([(1.31, 0.7, 0.8)]), B.now()); assert r and r["reason"] == "стоп" and abs(r["pnl_pct"] + 30.2) < 1e-6, r   # шорт: стоп 30%
it = dict(rule="DL", s="X", state="open", entry=1.0, t_open=T, t_sig=T, t_last=T, peak=1.0, end=B.now())
r = B.paper_step(it, mkc([(1.1, 0.5, 0.6)] * 3), B.now()); assert r and r["reason"] == "кінець торгів" and abs(r["pnl_pct"] - 39.8) < 1e-6, r
st = {}; B.DELIST[:] = [("OLDUSDT", 2.0, B.now() + 100 * H)]; B.WATCH[:] = [dict(s="ROCKUSDT", kind="A", px=3.0, hi72=3.3, serial=30, delist=False, oi72=0.5, from_lo=2.0, rng3=0.5, nospot=True, f=0.0),
                                                                           dict(s="DELUSDT", kind="B", px=1.0, hi72=1.2, serial=40, delist=True, oi72=0.5, from_lo=0.1, rng3=0.5, nospot=False, f=0.0)]
new = B.paper_signals(st); assert sorted((x["rule"], x["s"]) for x in new) == [("DL", "OLDUSDT"), ("SB", "ROCKUSDT"), ("SD", "ROCKUSDT")], new
assert [x for x in new if x["rule"] == "DL"][0]["late"] is True and abs([x for x in new if x["rule"] == "SD"][0]["level"] - 2.85) < 1e-9
B.DELIST.append(("NEWUSDT", 5.0, B.now() + 100 * H)); new = B.paper_signals(st); assert [(x["rule"], x["s"], x["late"]) for x in new] == [("DL", "NEWUSDT", False)], new   # повторів немає
class KApi:
    def pub(self, path, **p): return [[p["startTime"] + 1, "0", "5.1", "4.9", "5.0", "0", p["startTime"] + H]]
pm = []; B.paper_run(KApi(), st, pm.append); assert len(st["paper"]["items"]) == 4 and not pm, (st["paper"], pm)
json.loads(json.dumps(st))                                                                                      # стан серіалізується
print("паперовий облік: ок")

class DApi:
    def pub(self, path, **p): return [[0, "1", "1.01", "0.96", "1.0"], [0, "1", "1.02", "0.99", "1.02"]]
f, st, b = mk(); b.api = DApi(); p = {"s": "X", "t_sig": B.now() - 2 * 3600_000, "t_open": B.now(), "sig": {"px": 1.0}}
b.dip_note(p); assert p["dip"] == -0.04 and abs(p["fill_h"] - 2.0) < 0.01, p
b.api = None; p2 = {"s": "X", "t_sig": 0, "t_open": 1, "sig": {}}; b.dip_note(p2); assert "dip" not in p2        # без даних не падає
print("запис провалу перед входом: ок")

# ---- правила v2: лише S1b і лише монети з OI < $11 млн; вмикаються командою
f, st, b = mk(); st["cfg"] = dict(B.V2); f.px.update(V8USDT=1.0, V1BIG=1.0, V1OKUSDT=1.0)
g8 = sig("V8USDT", 1.0, ("S8",)); gbig = dict(sig("V1BIGUSDT", 1.0, ("S1b",)), oiusd=20e6); gok = dict(sig("V1OKUSDT", 1.0, ("S1b", "S8")), oiusd=5e6)
b.on_signals([g8, gbig, gok], REG)
assert [q["s"] for q in st["pending"]] == ["V1OKUSDT"] and st["pending"][0]["tags"] == ["S1b"], st["pending"]
assert g8["skip"] == "сетап не в правилах v2" and gbig["skip"] == "OI понад ліміт v2" and gok.get("taken") and "skip" not in gok
assert "v2" in B.rules_text(st) and "v1" in B.rules_text({})
f, st, b = mk(); b.on_signals([sig("V8USDT", 1.0, ("S8",))], REG); assert len(st["pending"]) == 1          # без команди — як раніше (v1)
json.loads(json.dumps(st))
print("правила v2: ок")

# ---- паперовий облік: новий лістинг (+24 год), шорт зі стопом 8 і тейком 12
st = {"paper": {"items": [], "seen": {}, "dl_init": True}}; B.DELIST[:] = []; B.WATCH[:] = []
B.NEWL[:] = [("NEWAUSDT", 2.0, B.now() - 25 * 3600_000), ("NEWBUSDT", 1.0, B.now() - 5 * 3600_000), ("NEWCUSDT", 1.0, B.now() - 40 * 3600_000)]
new = B.paper_signals(st); assert [(x["rule"], x["s"], x["state"]) for x in new] == [("NL", "NEWAUSDT", "open")], new
it = dict(rule="NL", s="X", state="open", entry=1.0, t_open=T, t_sig=T, t_last=T, peak=1.0)
r = B.paper_step(it, mkc([(1.05, 0.95, 1.0), (1.02, 0.87, 0.9)]), B.now()); assert r and r["reason"] == "тейк" and abs(r["pnl_pct"] - 11.9) < 1e-6, r
it = dict(rule="NL", s="X", state="open", entry=1.0, t_open=T, t_sig=T, t_last=T, peak=1.0)
r = B.paper_step(it, mkc([(1.09, 0.95, 1.0)]), B.now()); assert r and r["reason"] == "стоп" and abs(r["pnl_pct"] + 8.1) < 1e-6, r
it = dict(rule="NL", s="X", state="open", entry=1.0, t_open=T, t_sig=T, t_last=T, peak=1.0)
r = B.paper_step(it, mkc([(1.05, 0.95, 0.97)] * 80), B.now()); assert r and r["reason"] == "час", r
print("паперовий облік нового лістингу: ок")

# ---- паперовий облік: старт торгів KRW-пари на Upbit → шорт ф'ючерсу, стоп 15, тейк 15, 24 год
iso = lambda ms: time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(ms / 1000))
def up_fetch(markets, candles):
    return lambda path: [{"market": "KRW-" + m} for m in markets] + [{"market": "BTC-X%d" % i} for i in range(60)] if path == "/v1/market/all" else candles.get(path.split("KRW-")[1].split("&")[0])
st = {"paper": {"items": [], "seen": {}, "dl_init": True}}; B.DELIST[:] = []; B.WATCH[:] = []; B.NEWL[:] = []; old = B.now() - 30 * 86400_000
B.ALLF.clear(); B.ALLF.update({"AAAUSDT": (2.0, old), "1000BBBUSDT": (0.5, old), "CCCUSDT": (1.0, B.now() - 3 * 3600_000), "DDDUSDT": (3.0, old), "EEEUSDT": (4.0, old)})
B.upbit_starts(st, up_fetch(["BTC", "ETH"], {})); assert B.UPB == [] and st["paper"]["upbit"]["known"] == ["BTC", "ETH"]                    # перший виклик: лише запам'ятати
B.upbit_starts(st, lambda path: None); assert B.UPB == [] and st["paper"]["upbit"]["known"] == ["BTC", "ETH"]                               # Upbit недоступна — нічого не ламається
c1 = lambda mins: [{"candle_date_time_utc": iso(B.now() - mins * 60_000)}]
B.upbit_starts(st, up_fetch(["BTC", "ETH", "AAA", "BBB", "CCC", "DDD", "ZZZ"], {"AAA": c1(20), "BBB": c1(50), "CCC": c1(10), "ZZZ": c1(5)}))
assert sorted(x[0] for x in B.UPB) == ["1000BBBUSDT", "AAAUSDT"] and st["paper"]["upbit"]["wait"].keys() == {"DDD"}, (B.UPB, st["paper"]["upbit"])  # CCC: ф'ючерс молодший за добу; ZZZ: ф'ючерсу немає; DDD: торгів ще немає
new = B.paper_signals(st); assert sorted((x["rule"], x["s"], x["state"]) for x in new) == [("UP", "1000BBBUSDT", "open"), ("UP", "AAAUSDT", "open")] and new[0]["sig"]["upbit_late_min"] in (20, 50), new
B.upbit_starts(st, up_fetch(["BTC", "ETH", "AAA", "BBB", "CCC", "DDD", "ZZZ"], {"DDD": c1(300)})); assert B.UPB == [] and not st["paper"]["upbit"]["wait"]   # дізнались запізно (5 год) — не беремо
B.upbit_starts(st, up_fetch(["BTC", "ETH", "AAA", "BBB", "CCC", "DDD", "ZZZ", "EEE"], {"EEE": [{"candle_date_time_utc": iso(B.now() - k * 60_000)} for k in range(200)]})); assert B.UPB == []   # торги йдуть давно — не новий старт
assert B.paper_signals(st) == []                                                                                                              # повторно ті самі монети не додаються
it = dict(rule="UP", s="X", state="open", entry=1.0, t_open=T, t_sig=T, t_last=T, peak=1.0)
r = B.paper_step(it, mkc([(1.10, 0.95, 1.0), (1.16, 0.99, 1.1)]), B.now()); assert r and r["reason"] == "стоп" and abs(r["pnl_pct"] + 15.25) < 1e-6, r
it = dict(rule="UP", s="X", state="open", entry=1.0, t_open=T, t_sig=T, t_last=T, peak=1.0)
r = B.paper_step(it, mkc([(1.10, 0.84, 0.9)]), B.now()); assert r and r["reason"] == "тейк" and abs(r["pnl_pct"] - 14.75) < 1e-6, r
it = dict(rule="UP", s="X", state="open", entry=1.0, t_open=T, t_sig=T, t_last=T, peak=1.0)
r = B.paper_step(it, mkc([(1.05, 0.95, 0.97)] * 30), B.now()); assert r and r["reason"] == "час" and r["t_close"] - T <= 25 * 3600_000, r
B.ALLF["FFFUSDT"] = (7.0, old); f0 = up_fetch(["BTC", "ETH"], {}); B.upbit_starts(st, f0, up_fetch(["BTC"], {}))                              # Bithumb: окремий список пар і правило BH
B.upbit_starts(st, f0, up_fetch(["BTC", "FFF"], {"FFF": c1(15)})); assert B.UPB == [("FFFUSDT", 7.0, 15, "BH")], B.UPB
new = B.paper_signals(st); assert [(x["rule"], x["s"]) for x in new] == [("BH", "FFFUSDT")] and B.PAPER_RULES["BH"]["stop"] == 0.15
B.UPB[:] = []; json.loads(json.dumps(st))
print("паперовий облік старту на Upbit і Bithumb: ок")

# ---- оновлення: код, стягнутий вручну (файл новіший за процес), теж вважається оновленням
import subprocess as _sp, os as _os, types as _types
_real_run, _real_mt, _said = _sp.run, _os.path.getmtime, []
_diff = {"v": ""}
_sp.run = lambda cmd, **k: _types.SimpleNamespace(stdout=_diff["v"], returncode=0)
def _upd(force, mode="live"):
    B.MODE = mode; del _said[:]
    try:
        return B.git_update(_said.append, force=force)
    except SystemExit:
        return "restart"
_os.path.getmtime = lambda p: B.BORN - 100
assert _upd(False) is False and _upd(True) is False and not _said                          # нічого нового
_os.path.getmtime = lambda p: B.BORN + 100
assert _upd(False) is True and not _said and _upd(True) == "restart" and "перезапуск" in _said[0]   # код уже на диску: live чекає /update, /update перезапускає
_os.path.getmtime = lambda p: B.BORN - 100; _diff["v"] = "bot/bot.py\n"
assert _upd(False) is True and _upd(True) == "restart" and _upd(False, "dry") == "restart"   # звичайне оновлення з репозиторію
_sp.run, _os.path.getmtime = _real_run, _real_mt; B.MODE = "dry"
print("оновлення бота: ок")
