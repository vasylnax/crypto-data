"""Перевірка логіки бота на підставному брокері (без біржі): python3 bot/test_bot.py"""
import os, tempfile, json, time
os.environ["BOT_STATE_DIR"] = tempfile.mkdtemp(); os.environ["CAPITAL"] = "200"; os.environ["MAX_POS"] = "4"; os.environ["DAILY_LOSS"] = "6"; os.environ["L1_USD"] = "500"   # тести L1 написані під $500; у бота за замовчуванням $750
os.environ["LF_USD"] = "150"; os.environ["L1_KILL_USD"] = "1700"; os.environ["LF_KILL_USD"] = "1100"; os.environ["DAILY_LOSS_X"] = "1"   # тести LF і зупинок написані під суми до 29.12.2026 ($150; $1,700 / $1,100); типові значення перевіряються окремо внизу
os.environ["PS_USD"] = "300"; os.environ["PS_KILL_USD"] = "1000"   # тести PS написані під $300 і зупинку −$1,000; у бота за замовчуванням із 24.12.2026 — $550 і −$1,800
import bot as B
B.upbit_get = lambda path, base=None: None            # тести в мережу не ходять
B.bithumb_get = lambda path: None
B.bspot_get = lambda path: None
B.UNL_URL = "http://127.0.0.1:9/none"            # файл розблокувань у тестах недоступний

class Fake:
    def __init__(self): self.px = {}; self.orders = {}; self.pos = {}; self.prot = {}; self.net = {}; self.n = 0; self.fail_protect = False; self.log = []; self.done = set()
    def check(self): pass
    def prepare(self, s, lev=None): self.log.append(("prepare", s)); self.levs = getattr(self, "levs", {}); self.levs[s] = lev
    def limit_sell(self, s, qty, price, cid): self.n += 1; self.orders[self.n] = dict(s=s, qty=float(qty), price=float(price), status="NEW", filled=0.0); return self.n
    def limit_close(self, s, qty, price, side="SELL"):
        self.n += 1; self.orders[self.n] = dict(s=s, qty=float(qty), price=float(price), status="NEW", filled=0.0, close=True, side=side); return self.n
    def order(self, s, oid):
        o = self.orders[oid]
        if o.get("close"):
            return {"status": o["status"], "filled": o["filled"], "avg": o["price"]}
        if o["status"] == "NEW" and self.px[s] >= o["price"]:
            o["status"] = "FILLED"; o["filled"] = o["qty"]; self.pos[s] = (self.pos.get(s, (0.0, 0.0))[0] - o["qty"], o["price"])
        return {"status": o["status"], "filled": o["filled"], "avg": o["price"]}
    def cancel(self, s, oid): self.orders[oid]["status"] = "CANCELED"
    def positions(self):
        out = {}
        for s, (amt, e) in list(self.pos.items()):
            for o in self.orders.values():                                   # лімітки-тейки в стакані: лонгу (SELL) і шорту (BUY)
                if o.get("close") and o["s"] == s and o["status"] == "NEW" and amt > 0 and o.get("side", "SELL") == "SELL" and self.px[s] >= o["price"]:
                    q = min(o["qty"], amt); self.net[s] = self.net.get(s, 0) + (o["price"] - e) * q; amt -= q; self.pos[s] = (amt, e); o["status"] = "FILLED"; o["filled"] = q
                if o.get("close") and o["s"] == s and o["status"] == "NEW" and amt < 0 and o.get("side") == "BUY" and self.px[s] <= o["price"]:
                    q = min(o["qty"], -amt); self.net[s] = self.net.get(s, 0) + (e - o["price"]) * q; amt += q; self.pos[s] = (amt, e); o["status"] = "FILLED"; o["filled"] = q
            pr = self.prot.get(s, {})
            for kind, v in list(pr.items()):
                trig, qty, aid = v[:3]; lg = len(v) > 3 and v[3] == "SELL"
                hit = (self.px[s] <= trig if kind == "STOP_MARKET" else self.px[s] >= trig) if lg else (self.px[s] >= trig if kind == "STOP_MARKET" else self.px[s] <= trig)
                if hit and kind in ("STOP_MARKET", "TAKE_PROFIT_MARKET"):
                    q = min(qty, abs(amt))
                    if lg: self.net[s] = self.net.get(s, 0) + (trig - e) * q; amt -= q
                    else: self.net[s] = self.net.get(s, 0) + (e - trig) * q; amt += q
                    self.pos[s] = (amt, e); self.done.add(aid); del pr[kind]; break
            if amt: out[s] = amt
        return out
    def market_buy(self, s, qty):
        amt, e = self.pos.get(s, (0.0, 0.0)); self.pos[s] = (amt + float(qty), self.px[s]); self.log.append(("buy", s, float(qty))); return self.px[s], float(qty)
    def market_short(self, s, qty):
        amt, e = self.pos.get(s, (0.0, 0.0)); self.pos[s] = (amt - float(qty), self.px[s]); self.log.append(("short", s, float(qty))); return self.px[s], float(qty)
    def add_margin(self, s, usd):
        if getattr(self, "fail_margin", False): raise B.ApiError(-4051, "Isolated balance insufficient.")
        self.log.append(("margin", s, round(float(usd), 2)))
    def protect(self, s, kind, trig, qty, side="BUY"):
        if self.fail_protect: raise B.ApiError(-2021, "Order would immediately trigger.")
        self.n += 1; self.prot.setdefault(s, {})[kind] = (float(trig), float(qty), self.n, side); return self.n
    def protect_state(self, s, ids):
        live = {v[2] for v in self.prot.get(s, {}).values()}
        if all(i in live for i in ids): return "open"
        return "done" if any(i in self.done for i in ids) else "lost"
    def cancel_protect(self, s, ids):
        pr = self.prot.get(s, {})
        for k in [k for k, v in pr.items() if v[2] in (ids or [])]: del pr[k]
    def market_close(self, s, qty, side="BUY"):
        amt, e = self.pos[s]; q = min(float(qty), abs(amt))
        if side == "SELL": self.net[s] = self.net.get(s, 0) + (self.px[s] - e) * q; self.pos[s] = (amt - q, e)
        else: self.net[s] = self.net.get(s, 0) + (e - self.px[s]) * q; self.pos[s] = (amt + q, e)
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
f.pos["MIXUSDT"] = (f.pos["MIXUSDT"][0] - 100, 1.02); f.prot["MIXUSDT"]["MANUAL"] = (5.0, 100.0, 999, "BUY")   # твої 100 монет і твій ордер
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
# ---- N3: три паперові правила WS2 (CR, PS, LF) — без грошей
import threading
assert B.n3_pumps([1.0] * 1400) is None                                                                         # замало історії
cc = [1.0] * 3000
for a in (500, 1200, 2000, 2900):                                                                               # чотири сплески +60% за 72 год; останній — у межах останнього тижня, не рахується
    for j in range(a, a + 100): cc[j] = 1.6
assert B.n3_pumps(cc) == 2 and B.n3_pumps(cc[400:]) == 2, (B.n3_pumps(cc), B.n3_pumps(cc[400:]))               # у вікно 90 днів (без останнього тижня) потрапляють два
cc2 = list(cc)
for j in range(1500, 1600): cc2[j] = 1.6
assert B.n3_pumps(cc2) == 3
it = dict(rule="LF", s="X", state="open", entry=1.0, t_open=T, t_sig=T, t_last=T, peak=1.0)
r = B.paper_step(it, mkc([(1.3, 0.8, 1.2), (2.05, 1.1, 1.9)]), B.now()); assert r and r["reason"] == "тейк" and abs(r["pnl_pct"] - 99.75) < 1e-6 and r["best_pct"] == 105.0 and r["worst_pct"] == -20.0, r
it = dict(rule="LF", s="X", state="open", entry=1.0, t_open=T, t_sig=T, t_last=T, peak=1.0)
r = B.paper_step(it, mkc([(2.1, 0.49, 1.0)]), B.now()); assert r and r["reason"] == "стоп" and abs(r["pnl_pct"] + 50.55) < 1e-6, r        # стоп раніше за тейк; комісія 0.25% + 0.3% на стопі
it = dict(rule="CR", s="X", state="open", entry=1.0, t_open=T, t_sig=T, t_last=T, peak=1.0)
r = B.paper_step(it, mkc([(1.2, 0.9, 1.0), (1.1, 0.5, 0.6)]), B.now()); assert r and r["reason"] == "тейк" and abs(r["pnl_pct"] - 49.75) < 1e-6 and r["best_pct"] == 50.0 and r["worst_pct"] == -20.0, r
it = dict(rule="PS", s="X", state="open", entry=1.0, t_open=T, t_sig=T, t_last=T, peak=1.0)
r = B.paper_step(it, mkc([(1.51, 0.84, 1.0)]), B.now()); assert r and r["reason"] == "стоп" and abs(r["pnl_pct"] + 50.55) < 1e-6, r
it = dict(rule="PS", s="X", state="open", entry=1.0, t_open=T - 400 * H, t_sig=T, t_last=T, peak=1.0)
r = B.paper_step(it, mkc([(1.05, 0.9, 0.95)]), B.now()); assert r and r["reason"] == "час" and abs(r["pnl_pct"] - 4.75) < 1e-6, r          # 14 діб минуло
NOW = B.now(); H0 = NOW // H * H
B.HOLDF.update(chk=B.now(), d=None)                                           # стрічку власників у старих тестах не чіпаємо (і в мережу не ходимо)
class N3Api:
    OI = {"BIGUSDT": 2e7, "BIG2USDT": 2e7, "SMALLUSDT": 2e6, "SMALL2USDT": 2e6, "SMALL3USDT": 2e6, "PUMPUSDT": 5e6, "PUMP2USDT": 5e6, "DELUSDT": 2e7, "MIDUSDT": 5e6}
    CROWD = {"BIGUSDT": 3.0, "BIG2USDT": 2.5, "DELUSDT": 4.0}; FUND = {"SMALLUSDT": 0.30, "SMALL2USDT": 0.20, "SMALL3USDT": 0.40}; SUP = {"SMALLUSDT": 5e7, "SMALL3USDT": 2e8, "PUMPUSDT": 9e7}
    DTOP = {"PUMPUSDT": 0.3, "PUMP2USDT": 0.3, "MIDUSDT": 0.1}
    def __init__(self): self.calls = []
    def pub(self, path, **p):
        s = p.get("symbol"); self.calls.append((path, s))
        if path == "/fapi/v1/openInterest": return {"openInterest": str(self.OI[s])}                           # ціна в тесті = 1
        if path.endswith("globalLongShortAccountRatio"): return [{"longShortRatio": str(self.CROWD[s]), "timestamp": NOW}]
        if path == "/fapi/v1/fundingRate":                                                                      # 21 виплата за 7 діб + одна рівно на межі години (не рахується)
            n = 21; return [{"fundingRate": str(self.FUND[s] / 100 / n), "fundingTime": H0 - (k + 1) * 8 * H + 5} for k in range(n)] + [{"fundingRate": "0.01", "fundingTime": H0}]
        if path.endswith("openInterestHist"): return [{"CMCCirculatingSupply": str(self.SUP.get(s, 0)), "sumOpenInterest": "1", "sumOpenInterestValue": "1"}]
        if path.endswith("topLongShortPositionRatio"):
            return [{"longShortRatio": str(1.0 + (self.DTOP[s] if k == 288 else 0.0)), "timestamp": NOW - (288 - k) * 300_000} for k in range(289)][::-1]     # зворотний порядок — сортуємо самі
        if path == "/fapi/v1/klines": return [[H0 - (3000 - k) * H if "endTime" not in p else H0 - (4500 - k) * H, "0", "0", "0", str(cc2[1500 + k] if "endTime" not in p else cc2[k]), "0", (H0 - (3000 - k) * H if "endTime" not in p else H0 - (4500 - k) * H) + H - 1] for k in range(1500)]
        raise KeyError(path)
names3 = list(N3Api.OI); dkk = [[0, "1", "1", "1", "1"]] * 91; dkp = [[0, "1", "1.7", "1", "1"]] * 91
sc = dict(syms=names3, tick={s: {"lastPrice": "1", "quoteVolume": "5000000"} for s in names3},
          info={s: {"delist": s == "DELUSDT", "onboard": NOW - 100 * 86400_000} for s in names3}, dk={s: (dkp if s.startswith("PUMP") or s == "MIDUSDT" else dkk) for s in names3})
na = N3Api(); sg = B.n3_scan(na, sc, spots={"PUMP", "PUMP2", "MID", "BIG"}, spot_net=lambda s: {"PUMPUSDT": -0.05, "PUMP2USDT": -0.01}.get(s), pace=0)
assert sorted((r, s) for r, s, _, _ in sg) == [("CR", "BIGUSDT"), ("LF", "SMALLUSDT"), ("PS", "PUMPUSDT")], sg
d3 = {r: g for r, s, _, g in sg}; assert d3["CR"]["crowd"] == 3.0 and abs(d3["LF"]["fsum7"] - 0.30) < 1e-6 and d3["LF"]["cap"] == 5e7 and d3["PS"]["pumps"] == 3 and d3["PS"]["snet24"] == -0.05 and d3["PS"]["cap"] == 9e7, d3
assert not any(s == "DELUSDT" for _, s in na.calls) and ("/futures/data/topLongShortPositionRatio", "BIGUSDT") not in na.calls           # делістинг не чіпаємо; без «розмаху 90 днів» PS не перевіряємо
# TA (лише папір, 12.12.2026): ціна >= +58.12% над мінімумом 90 діб і лонг/шорт рахунків топ-трейдерів >= 3.171
class TAApi(N3Api):
    OI = dict(N3Api.OI, FARUSDT=5e6, FAR2USDT=5e6, NEARUSDT=5e6); TOPACC = {"FARUSDT": 3.5, "FAR2USDT": 3.0}
    def pub(self, path, **p):
        if path.endswith("topLongShortAccountRatio"):
            self.calls.append((path, p.get("symbol"))); return [{"longShortRatio": str(self.TOPACC[p["symbol"]]), "timestamp": NOW}]
        return N3Api.pub(self, path, **p)
names4 = names3 + ["FARUSDT", "FAR2USDT", "NEARUSDT"]; dkf = [[0, "1", "1", "0.6", "1"]] * 91; dkn = [[0, "1", "1", "0.7", "1"]] * 91
sc4 = dict(syms=names4, tick={s: {"lastPrice": "1", "quoteVolume": "5000000"} for s in names4}, info={s: {"delist": s == "DELUSDT", "onboard": NOW - 100 * 86400_000} for s in names4},
           dk=dict(sc["dk"], FARUSDT=dkf, FAR2USDT=dkf, NEARUSDT=dkn))
ta = TAApi(); sg4 = B.n3_scan(ta, sc4, spots={"PUMP", "PUMP2", "MID", "BIG"}, spot_net=lambda s: {"PUMPUSDT": -0.05, "PUMP2USDT": -0.01}.get(s), pace=0)
assert sorted((r, s) for r, s, _, _ in sg4) == [("CR", "BIGUSDT"), ("LF", "SMALLUSDT"), ("PS", "PUMPUSDT"), ("TA", "FARUSDT")], sg4
g4 = [g for r, s, _, g in sg4 if r == "TA"][0]; assert g4["topacc"] == 3.5 and abs(g4["lo90"] - 0.667) < 1e-3 and g4["oiusd"] == 5e6, g4
assert ("/futures/data/topLongShortAccountRatio", "NEARUSDT") not in ta.calls and ("/futures/data/topLongShortAccountRatio", "BIGUSDT") not in ta.calls     # без «далеко над дном» рахунки топів не запитуємо
assert B.PAPER_RULES["TA"] == dict(B.PAPER_RULES["PS"], hold=720) and "TA" in B.N3_RULES and "TA" in B.N3_NAMES
# HL / HS (лише папір, 18.12.2026): склад власників зі стрічки + фандинг за добу / позиції топ-трейдерів
class HApi(N3Api):
    OI = dict(N3Api.OI, HLAUSDT=5e6, HLBUSDT=5e6, HLCUSDT=5e6, HLDUSDT=5e6, HSAUSDT=5e6, HSBUSDT=5e6); F24 = {"HLAUSDT": 0.045, "HLBUSDT": 0.03, "HLCUSDT": 0.06, "HLDUSDT": 0.06, "BIGUSDT": 0.09, "HSAUSDT": 0.03}
    TOPPOS = {"HSAUSDT": 2.5, "HSBUSDT": 2.0}
    def pub(self, path, **p):
        if path == "/fapi/v1/fundingRate" and p.get("symbol") is None:          # усі монети одним запитом: три виплати за добу, одна рівно добу тому (не рахується), одна щойно (рахується)
            self.calls.append((path, None)); assert p["limit"] == 1000 and p["startTime"] >= H0 - 24 * H and p["endTime"] > H0, p; rows = []
            for q, v in self.F24.items():
                rows += [{"symbol": q, "fundingRate": str(v / 100 / 3), "fundingTime": H0 - k * 8 * H + 7} for k in range(3)] + [{"symbol": q, "fundingRate": "0.01", "fundingTime": H0 - 24 * H + 7}]
            return sorted(rows, key=lambda x: x["fundingTime"])
        if path.endswith("topLongShortPositionRatio") and p.get("limit") == 1:
            self.calls.append((path, p["symbol"])); return [{"longShortRatio": str(self.TOPPOS[p["symbol"]]), "timestamp": NOW}]
        return N3Api.pub(self, path, **p)
names5 = names3 + ["HLAUSDT", "HLBUSDT", "HLCUSDT", "HLDUSDT", "HSAUSDT", "HSBUSDT"]
sc5 = dict(syms=names5, tick={q: {"lastPrice": "1", "quoteVolume": "5000000"} for q in names5}, info={q: {"delist": q == "DELUSDT", "onboard": NOW - (10 if q == "HLDUSDT" else 100) * 86400_000} for q in names5},
           dk=dict(sc["dk"], **{q: dkk for q in names5 if q not in sc["dk"]}))
hfd = {"g": {"HLAUSDT": [0.15, 0.2, 0.1, 50], "HLBUSDT": [0.15, 0.2, 0.1, 50], "HLCUSDT": [0.35, 0.2, 0.1, 50], "HLDUSDT": [0.10, 0.2, 0.1, 50], "BIGUSDT": [0.10, 0.3, 0.2, 50], "HSAUSDT": [0.5, 0.4, 0.0, 50], "DELUSDT": [0.1, 0.1, 0.1, 50]},
       "dw": {"HSAUSDT": 0.02, "HSBUSDT": 0.02, "HLAUSDT": 0.001, "BIGUSDT": None}}
ha = HApi(); sg5 = B.n3_scan(ha, sc5, spots={"PUMP", "PUMP2", "MID", "BIG"}, spot_net=lambda q: {"PUMPUSDT": -0.05, "PUMP2USDT": -0.01}.get(q), pace=0, hold=hfd)
assert sorted((r, q) for r, q, _, _ in sg5) == [("CR", "BIGUSDT"), ("HL", "BIGUSDT"), ("HL", "HLAUSDT"), ("HS", "HSAUSDT"), ("LF", "SMALLUSDT"), ("PS", "PUMPUSDT")], sorted((r, q) for r, q, _, _ in sg5)
g5 = {(r, q): g for r, q, _, g in sg5}; assert abs(g5[("HL", "HLAUSDT")]["fsum24"] - 0.045) < 1e-9 and g5[("HL", "HLAUSDT")]["top1"] == 0.15 and g5[("HS", "HSAUSDT")] == {"toppos": 2.5, "d_whale": 0.02, "top1": 0.5, "oiusd": 5000000}, g5
assert sum(1 for c in ha.calls if c == ("/fapi/v1/fundingRate", None)) == 1 and ("/futures/data/topLongShortPositionRatio", "HLAUSDT") not in ha.calls     # фандинг за добу — один запит на всіх; позиції топів — лише де гаманці добирають
# фандинг рівно 0.03% (звичайний) не проходить; найбільший гаманець 35% не проходить; ф'ючерс молодший за 30 діб не проходить; без стрічки правила мовчать
assert not any(r in ("HL", "HS") for r, _, _, _ in B.n3_scan(HApi(), sc5, spots={"PUMP"}, spot_net=lambda q: None, pace=0, hold={})) and B.holders() is None
class PgApi:                                                                   # fund24: дві сторінки по 1000 записів, повтор на межі сторінок не подвоює суму
    def __init__(self): self.n = 0
    def pub(self, path, **p):
        self.n += 1; rows = [{"symbol": "S%d" % (k % 700), "fundingRate": "0.0001", "fundingTime": H0 - 23 * H + (k // 700) * 8 * H + k % 700} for k in range(2100)]
        rows = [x for x in rows if p["startTime"] <= x["fundingTime"] <= p["endTime"]]; return rows[:1000]
pg = PgApi(); f24 = B.fund24(pg, H0); assert len(f24) == 700 and all(abs(v - 0.03) < 1e-9 for v in f24.values()) and pg.n == 3, (len(f24), pg.n)
B.HOLDF.update(chk=0); dd = B.holders(fetch=lambda: {"t": B.now() // 1000, "g": {"AUSDT": [0.1, 0.2, 0.3, 50]}, "dw": {}}); assert dd["g"]["AUSDT"][0] == 0.1 and B.holders()["dw"] == {}
B.HOLDF.update(t=B.now() - 80 * 3600_000); assert B.holders() is None; B.HOLDF.update(chk=B.now(), d=None)                        # стрічка старша за 3 доби — правила мовчать
assert B.PAPER_RULES["HL"]["side"] == 1 and B.PAPER_RULES["HL"]["hold"] == 336 and B.PAPER_RULES["HS"]["side"] == -1 and B.PAPER_RULES["HS"]["tp"] == 0.30 and {"HL", "HS"} <= set(B.N3_RULES) & set(B.N3_NAMES)
it = dict(rule="HL", s="X", state="open", entry=1.0, t_open=T, t_sig=T, t_last=T, peak=1.0)
r = B.paper_step(it, mkc([(1.5, 0.9, 1.2), (2.01, 1.1, 1.9)]), B.now()); assert r and r["reason"] == "тейк" and abs(r["pnl_pct"] - 99.75) < 1e-6, r
it = dict(rule="HS", s="X", state="open", entry=1.0, t_open=T, t_sig=T, t_last=T, peak=1.0)
r = B.paper_step(it, mkc([(1.1, 0.75, 0.8)]), B.now()); assert r is None and it["state"] == "open", r                                                 # −25% — ще не тейк (у HS тейк 30% з 29.12.2026)
r = B.paper_step(it, mkc([(1.1, 0.69, 0.7)]), B.now()); assert r and r["reason"] == "тейк" and abs(r["pnl_pct"] - 29.75) < 1e-6, r
it = dict(rule="HS", s="X", state="open", entry=1.0, t_open=T, t_sig=T, t_last=T, peak=1.0)
r = B.paper_step(it, mkc([(1.51, 0.3, 0.4)]), B.now()); assert r and r["reason"] == "стоп" and abs(r["pnl_pct"] + 50.55) < 1e-6, r
mh = B.n3_h_text([{"rule": "HL", "s": "HLAUSDT", "entry": 0.5, "sig": {"fsum24": 0.045, "top1": 0.15}}, {"rule": "HS", "s": "HSAUSDT", "entry": 2.0, "sig": {"toppos": 2.5, "d_whale": 0.02}}, {"rule": "PS", "s": "ZUSDT", "entry": 1}])
assert len(mh) == 2 and "лонг HLAUSDT по 0.5" in mh[0] and "+0.045%" in mh[0] and "15.0%" in mh[0] and "шорт HSAUSDT по 2.0" in mh[1] and "2.50" in mh[1] and "+2.0% емісії" in mh[1] and "без тейка" in mh[1], mh
mh = B.n3_h_text([{"rule": "HL", "s": "A%dUSDT" % k, "entry": 1, "sig": {}} for k in range(5)]); assert len(mh) == 1 and "нових 5" in mh[0] and "A0, A1" in mh[0], mh
it4 = dict(rule="TA", s="FARUSDT", state="open", entry=1.0, t_open=T, t_sig=T, t_last=T, peak=1.0); r4 = B.paper_step(it4, [(T + H, 1.0, 0.84, 0.86)], T + 2 * H); assert r4 and r4["reason"].startswith("тейк") and abs(r4["pnl_pct"] - 14.75) < 0.01, r4
it4 = dict(rule="TA", s="FARUSDT", state="open", entry=1.0, t_open=T, t_sig=T, t_last=T, peak=1.0); r4 = B.paper_step(it4, [(T + H, 1.51, 1.0, 1.4)], T + 2 * H); assert r4 and r4["reason"].startswith("стоп") and abs(r4["pnl_pct"] + 50.55) < 0.01, r4
st = {"paper": {"items": [], "seen": {}, "dl_init": True}}; new = B.n3_add(st, sg); assert len(new) == 3 and all(x["state"] == "open" and x["entry"] == 1.0 for x in new)
assert B.n3_add(st, sg) == [] and len(st["paper"]["items"]) == 3                                                # повторно — ні: позиція відкрита
st["paper"]["items"].clear(); assert B.n3_add(st, sg) == []                                                     # і після закриття — пауза 7 діб
for k in st["paper"]["seen"]: st["paper"]["seen"][k] -= 169 * H
assert len(B.n3_add(st, sg)) == 3
pm = []; B.DELIST[:] = []; B.WATCH[:] = []; B.NEWL[:] = []; B.UPB[:] = []; B.paper_run(KApi(), st, pm.append)   # звичайний паперовий цикл правила N3 не чіпає
assert all("last_px" not in x for x in st["paper"]["items"]) and len(st["paper"]["items"]) == 3 and not pm, (st["paper"]["items"], pm)
class N3Run:                                                                                                    # супровід: PS закривається тейком, решта лишаються
    def pub(self, path, **p):
        if path == "/fapi/v1/klines": return [[p["startTime"] + 1, "0", "1.02", "0.84" if p["symbol"] == "PUMPUSDT" else "0.98", "0.9", "0", p["startTime"] + H]]
        if path == "/fapi/v1/fundingRate": return [{"fundingRate": "0.001", "fundingTime": 1}, {"fundingRate": "0.002", "fundingTime": 2}]
        raise KeyError(path)
for x in st["paper"]["items"]: x["t_last"] = NOW - 3 * H; x["t_open"] = NOW - 3 * H
n0 = len(open(B.PAPER).read().splitlines()) if os.path.exists(B.PAPER) else 0; lk = threading.RLock(); st["paper"]["n3_day"] = time.strftime("%Y-%m-%d", time.gmtime())
B.n3_job(N3Run(), st, lk, pm.append, scan_fn=lambda api: [], delay=0); assert not pm, pm                         # підсумок сьогодні вже був — без повідомлень
rec = json.loads(open(B.PAPER).read().splitlines()[-1]); assert len(open(B.PAPER).read().splitlines()) == n0 + 1 and rec["rule"] == "PS" and rec["reason"] == "тейк", rec
assert abs(rec["pnl_pct"] - 14.75) < 1e-6 and abs(rec["fund_pct"] - 0.3) < 1e-6 and abs(rec["pnl_f_pct"] - 15.05) < 1e-6, rec                # шорт отримує додатний фандинг
assert sorted(x["rule"] for x in st["paper"]["items"]) == ["CR", "LF"] and st["paper"]["n3_closed"] == ["PS PUMP +15.1% (тейк)"], st["paper"]
assert all(x.get("last_px") == 0.9 for x in st["paper"]["items"]), st["paper"]["items"]                          # відкриті позиції супроводжуються
txt = B.n3_text(st); assert "CR" in txt and "закрито 1" in txt and "відкрито 1" in txt and "+10.0%" in txt, txt  # шорт CR: ціна 1.0 -> 0.9
out = []; B.command("/paper", st, None, out.append); assert out and out[0] == txt
g0 = time.gmtime; st["paper"]["n3_day"] = "x"                                                                    # новий день, 08:00 UTC: підсумок за добу один раз
try:
    time.gmtime = lambda *a: g0(*a) if a else g0(8 * 3600)
    B.n3_job(N3Run(), st, lk, pm.append, scan_fn=lambda api: [("CR", "NEWUSDT", 2.0, {"crowd": 3.1, "oiusd": 2e7})], delay=0)
    assert len(pm) == 1 and "За добу нових: CR NEW" in pm[0] and "PS PUMP +15.1% (тейк)" in pm[0] and st["paper"]["n3_closed"] == [] and st["paper"]["n3_new"] == [], pm
    B.n3_job(N3Run(), st, lk, pm.append, scan_fn=lambda api: [], delay=0); assert len(pm) == 1                   # удруге за добу — ні
finally:
    time.gmtime = g0
assert json.loads(open(B.SIGNALS).read().splitlines()[-1])["tags"] == ["CR"]                                     # сигнал записано в журнал
# нові сигнали CR отримують у журнал капіталізацію, OI/кап, mp90, vol7 (AUD-1); на торгівлю не впливає
class N3X:
    def pub(self, path, **p):
        if path == "/futures/data/openInterestHist": return [{"CMCCirculatingSupply": "1000000", "sumOpenInterest": "1"}]
        if path == "/fapi/v1/klines":
            if "startTime" in p: return []
            n = 1500; t1 = p.get("endTime", NOW - H)
            return [[t1 - (n - i) * H, "0", "0", "0", str(1.5 if ("endTime" in p and 1200 <= i < 1220) else 1.0), "0", t1 - (n - i) * H + H - 1] for i in range(n)]
        raise KeyError(path)
x = B.n3_extra(N3X(), "CRXUSDT", 2.0, 4e5); assert x["cap"] == 2000000 and x["om"] == 0.2 and x["mp90"] == 0.5 and x["vol7"] == 0.0, x
st2 = {"paper": {"items": [], "seen": {}, "dl_init": True, "n3_day": time.strftime("%Y-%m-%d", time.gmtime())}}
B.n3_job(N3X(), st2, lk, pm.append, scan_fn=lambda api: [("CR", "CRXUSDT", 2.0, {"crowd": 3.3, "oiusd": 4e5}), ("LF", "LFXUSDT", 1.0, {"oiusd": 1e6})], delay=0)
it = [q for q in st2["paper"]["items"] if q["rule"] == "CR"][0]; assert it["sig"]["mp90"] == 0.5 and it["sig"]["om"] == 0.2 and it["sig"]["crowd"] == 3.3 and "mp90" not in [q for q in st2["paper"]["items"] if q["rule"] == "LF"][0]["sig"], st2["paper"]["items"]
assert B.n3_extra(N3Run(), "CRXUSDT", 2.0, 4e5) == {}                                                             # біржа не відповіла — порожньо, без помилок
# позицію, яку вже закрив інший потік, удруге не закриваємо і не пишемо
class N3Race(N3Run):
    def pub(self, path, **p):
        if path == "/fapi/v1/klines" and "startTime" in p and st3["paper"]["items"]:
            st3["paper"]["items"].clear()                                                                          # «інший потік» устиг першим
        return N3Run.pub(self, path, **p)
st3 = {"paper": {"items": [dict(rule="PS", s="PUMPUSDT", t_sig=NOW - 3 * H, t_last=NOW - 3 * H, state="open", entry=1.0, t_open=NOW - 3 * H, peak=1.0, sig={})], "seen": {}, "dl_init": True, "n3_day": time.strftime("%Y-%m-%d", time.gmtime())}}
n1 = len(open(B.PAPER).read().splitlines()); B.n3_job(N3Race(), st3, lk, pm.append, scan_fn=lambda api: [], delay=0); assert len(open(B.PAPER).read().splitlines()) == n1 and not st3["paper"].get("n3_closed")
json.loads(json.dumps(st)); print("паперові правила WS2 (CR, PS, LF): ок")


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
B.UPB[:] = []
# SL: старт спот-торгів на Binance для монети з ф'ючерсом (папір)
def sp_fetch(bases, first):
    return lambda path: [{"symbol": b + "USDT", "price": "1"} for b in bases] + [{"symbol": "X%dBTC" % i, "price": "1"} for i in range(60)] if path == "/api/v3/ticker/price" else first.get(path.split("symbol=")[1].split("USDT&")[0])
k1 = lambda mins: [[B.now() - mins * 60_000, "1", "1", "1", "1"]]
B.ALLF.update({"GGGUSDT": (9.0, old), "HHHUSDT": (8.0, old), "IIIUSDT": (6.0, B.now() - 5 * 3600_000), "JJJUSDT": (5.0, old), "1000KKKUSDT": (4.0, old)})
B.spot_starts(st, sp_fetch(["BTC", "ETH"], {})); assert B.UPB == [] and st["paper"]["bspot"]["known"] == ["BTC", "ETH"]                        # перший виклик: лише запам'ятати
B.spot_starts(st, lambda path: None); assert B.UPB == [] and st["paper"]["bspot"]["known"] == ["BTC", "ETH"]                                 # спот недоступний
allb = ["BTC", "ETH", "GGG", "HHH", "III", "JJJ", "KKK", "QQQ", "WWW"]
B.spot_starts(st, sp_fetch(allb, {"GGG": k1(20), "III": k1(90), "JJJ": k1(400), "KKK": k1(75), "QQQ": k1(100)}))
assert B.UPB == [("1000KKKUSDT", 4.0, 75, "SL")] and st["paper"]["bspot"]["wait"].keys() == {"GGG", "HHH", "WWW"}, (B.UPB, st["paper"]["bspot"])  # GGG: ще не минула година; HHH, WWW: торгів немає; III: ф'ючерс молодший за добу; JJJ: запізно; QQQ: ф'ючерсу немає
new = B.paper_signals(st); assert [(x["rule"], x["s"], x["state"], x["sig"]) for x in new] == [("SL", "1000KKKUSDT", "open", {"spot_late_min": 75})], new
B.UPB[:] = []; B.spot_starts(st, sp_fetch(allb, {"GGG": k1(65)})); assert B.UPB == [("GGGUSDT", 9.0, 65, "SL")] and st["paper"]["bspot"]["wait"].keys() == {"HHH", "WWW"}   # година минула — сигнал
it = dict(rule="SL", s="X", state="open", entry=1.0, t_open=T, t_sig=T, t_last=T, peak=1.0)
r = B.paper_step(it, mkc([(1.30, 0.40, 0.5), (1.51, 0.5, 1.2)]), B.now()); assert r and r["reason"] == "стоп" and abs(r["pnl_pct"] + 50.55) < 1e-6, r    # тейку немає; стоп 50% + витрати 0.25% + 0.3%
it = dict(rule="SL", s="X", state="open", entry=1.0, t_open=T, t_sig=T, t_last=T, peak=1.0)
r = B.paper_step(it, mkc([(1.05, 0.80, 0.9)] * 170), B.now()); assert r and r["reason"] == "час" and abs(r["pnl_pct"] - 9.75) < 1e-6 and 167 * 3600_000 <= r["t_close"] - T <= 169 * 3600_000, r
# UN: шорт за 7 діб до розблокування > 10% (папір)
B.UPB[:] = []; d0 = B.now() // 86400_000 * 86400; young = B.now() - 5 * 86400_000; old90 = B.now() - 90 * 86400_000; B.ALLF.update({"LLLUSDT": (3.0, old90), "MMMUSDT": (2.0, old90), "NNNUSDT": (1.0, young), "OOOUSDT": (1.5, old90), "PPPUSDT": (2.5, old90)})
feed = lambda upd=None: lambda: {"updated": upd or B.now(), "ev": [{"s": "LLLUSDT", "day": d0 + 6 * 86400, "pct": 0.25, "cat": "insiders"}, {"s": "MMMUSDT", "day": d0 + 6 * 86400, "pct": 0.07, "cat": "x"},
                                                                  {"s": "NNNUSDT", "day": d0 + 6 * 86400, "pct": 0.5, "cat": "x"}, {"s": "OOOUSDT", "day": d0 + 8 * 86400, "pct": 0.3, "cat": "x"},
                                                                  {"s": "PPPUSDT", "day": d0 + 5 * 86400, "pct": 0.3, "cat": "x"}, {"s": "ZZZZUSDT", "day": d0 + 6 * 86400, "pct": 0.4, "cat": "x"}, {"bad": 1}]}
real_now = B.now; B.now = lambda: d0 * 1000 + 2 * 3600_000                                                                                   # друга година доби D−6
B.unl_starts(feed()); assert B.UPB == [("LLLUSDT", 3.0, 25.0, "UN")], B.UPB     # MMM: менше 10%; NNN: ф'ючерс молодий; OOO: ще рано; PPP: день входу минув; ZZZZ: ф'ючерсу немає
new = B.paper_signals(st); assert [(x["rule"], x["s"], x["state"], x["sig"]) for x in new] == [("UN", "LLLUSDT", "open", {"unlock_pct": 25.0})], new
B.UPB[:] = []; B.now = lambda: d0 * 1000 + 7 * 3600_000; B.unl_starts(feed()); assert B.UPB == []                                            # після перших 6 год доби не входимо
B.now = lambda: d0 * 1000 + 2 * 3600_000; B.unl_starts(feed(d0 * 1000 - 5 * 86400_000)); assert B.UPB == []                                  # файл старший за 4 доби — подій немає
def boom(): raise OSError("x")
B.unl_starts(boom); assert B.UPB == []; B.now = real_now                                                                                      # файл недоступний — нічого не ламається
it = dict(rule="UN", s="X", state="open", entry=1.0, t_open=T, t_sig=T, t_last=T, peak=1.0)
r = B.paper_step(it, mkc([(1.31, 0.9, 1.2)]), B.now()); assert r and r["reason"] == "стоп" and abs(r["pnl_pct"] + 30.55) < 1e-6, r
it = dict(rule="UN", s="X", state="open", entry=1.0, t_open=T, t_sig=T, t_last=T, peak=1.0)
r = B.paper_step(it, mkc([(1.05, 0.85, 0.9)] * 245), B.now()); assert r and r["reason"] == "час" and 239 * 3600_000 <= r["t_close"] - T <= 241 * 3600_000, r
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

# ---- лонг L1: вмикається лише /l1; вхід по ринку, стоп 34% (до 12.12.2026 — 30%), тейк +100%; окремі ліміти; умова зупинки
def l1sig(s, px, **kw): return dict(dict(s=s, px=px, tick="0.0001", step="1", min_notional=5, om=0.3, lo90r=1.0, mp=0.3, qv24=9e6), **kw)
f, st, b = mk(); f.px["LONGUSDT"] = 1.0
g = l1sig("LONGUSDT", 1.0); b.on_l1([g]); assert not st["open"] and g["skip"].startswith("лонг L1 не ввімкнено"), g          # без /l1 нічого
st["l1_on"] = True; g = l1sig("LONGUSDT", 1.0); b.on_l1([g]); p = st["open"][0]
assert g.get("taken") and p["side"] == "L" and p["qty"] == 500 and abs(p["stop"] - 0.66) < 2e-4 and abs(p["tp"] - 2.0) < 1e-9, p
assert f.prot["LONGUSDT"]["STOP_MARKET"][3] == "SELL" and "TAKE_PROFIT_MARKET" not in f.prot["LONGUSDT"] and ("prepare", "LONGUSDT") in f.log and ("buy", "LONGUSDT", 500.0) in f.log
tpo = f.orders[p["tp_oid"]]; assert tpo["close"] and abs(tpo["price"] - 2.0) < 1e-9 and tpo["qty"] == 500, tpo                    # тейк — лімітка в стакані
f.px["LONGUSDT"] = 2.05; b.tick(); assert not st["open"], st["open"]                                                             # тейк +100%
rec = json.loads(open(B.TRADES).read().strip().splitlines()[-1]); assert rec["side"] == "L" and rec["tags"] == ["L1"] and rec["net_pct"] > 99, rec
g = l1sig("LONGUSDT", 1.0); b.on_l1([g]); assert g["skip"] == "перерва L1 по монеті", g                                           # 7 діб по монеті
f.px["LSTOPUSDT"] = 1.0; b.on_l1([l1sig("LSTOPUSDT", 1.0)]); f.px["LSTOPUSDT"] = 0.65; b.tick()
rec = json.loads(open(B.TRADES).read().strip().splitlines()[-1]); assert not st["open"] and rec["net_pct"] < -33, rec              # стоп 34% (рішення користувача 12.12.2026)
_ext_h = B.L1["ext_h"]; B.L1["ext_h"] = 0                                                                                       # продовження вимкнено: закриття за часом, як раніше
f.px["LTIMEUSDT"] = 1.0; b.on_l1([l1sig("LTIMEUSDT", 1.0)]); st["open"][0]["t_open"] -= 719 * 3600_000; b.tick(); assert st["open"]   # 30 діб ще не минуло
oid_t = st["open"][0]["tp_oid"]; st["open"][0]["t_open"] -= 2 * 3600_000; f.px["LTIMEUSDT"] = 1.1; b.tick(); b.tick()
assert f.orders[oid_t]["status"] == "CANCELED"                                                                                # лімітку-тейк знято при закритті по часу
rec = json.loads(open(B.TRADES).read().strip().splitlines()[-1]); assert not st["open"] and rec["reason"] == "час" and f.pos["LTIMEUSDT"][0] == 0 and rec["net_pct"] > 9, rec
B.L1["ext_h"] = _ext_h
# продовження L1 (L1X2): на кінець строку OI/кап >= 0.40 → ще 30 діб із тими самими стопом і тейком, один раз
class OmApi:
    def __init__(self, om): self.om = om; self.n = 0
    def pub(self, path, **p):
        self.n += 1
        if self.om is None: raise OSError("немає даних")
        return [{"sumOpenInterest": str(self.om * 1000), "CMCCirculatingSupply": "1000"}]
f.px["LEXTUSDT"] = 1.0; b.on_l1([l1sig("LEXTUSDT", 1.0)]); p = st["open"][0]; stop0, tp0, oid0 = p["stop"], p["tp"], p["tp_oid"]; b.api = OmApi(0.55)
p["t_open"] -= 719 * 3600_000; b.tick(); assert b.api.n == 0 and not p.get("ext")                                                  # до кінця строку OI не питаємо
p["t_open"] -= 2 * 3600_000; f.px["LEXTUSDT"] = 0.9; n0 = len(msgs); b.tick()
assert st["open"] == [p] and p["ext"] == 1 and p["hold_h"] == 1440 and p["ext_om"] == 0.55 and p["stop"] == stop0 and p["tp"] == tp0 and f.orders[oid0]["status"] == "NEW" and "тримаю ще 30 діб" in msgs[-1] and len(msgs) == n0 + 1, (p, msgs[-1])
b.tick(); assert st["open"] == [p] and len(msgs) == n0 + 1                                                                        # повторно не продовжує і не пише
p["t_open"] -= 720 * 3600_000; b.api = OmApi(0.9); b.tick(); b.tick()                                                              # другий строк минув — закриття за часом без перевірки
rec = json.loads(open(B.TRADES).read().strip().splitlines()[-1]); assert not st["open"] and rec["s"] == "LEXTUSDT" and rec["reason"] == "час" and rec["ext"] == 1 and rec["ext_om"] == 0.55 and b.api.n == 0, rec
for om, sym in ((0.39, "LLOWUSDT"), (7.0, "LBADUSDT")):                                                                           # OI/кап нижче порога або зламані дані — закриття за часом
    f.px[sym] = 1.0; b.on_l1([l1sig(sym, 1.0)]); p = st["open"][0]; b.api = OmApi(om); p["t_open"] -= 721 * 3600_000; b.tick(); b.tick()
    rec = json.loads(open(B.TRADES).read().strip().splitlines()[-1]); assert not st["open"] and rec["s"] == sym and rec["reason"] == "час" and not rec["ext"] and rec["ext_om"] == om, rec
f.px["LNODUSDT"] = 1.0; b.on_l1([l1sig("LNODUSDT", 1.0)]); p = st["open"][0]; b.api = OmApi(None); p["t_open"] -= 720 * 3600_000 + 60_000; b.tick()
assert st["open"] == [p] and not p.get("ext") and b.api.n == 1; b.tick(); assert b.api.n == 1                                       # даних немає: чекаємо, перевірка не частіше ніж раз на 5 хв
p["ext_chk"] -= 301_000; p["t_open"] -= 3600_000; b.tick(); b.tick()                                                              # минула година без даних — закриття за часом
rec = json.loads(open(B.TRADES).read().strip().splitlines()[-1]); assert not st["open"] and rec["s"] == "LNODUSDT" and rec["reason"] == "час" and not rec["ext"], rec
b.api = OmApi(0.9); assert b.l1_extend({"tags": ["LF"], "s": "X", "t_open": 0, "hold_h": 720}) is False and b.api.n == 0             # інші лонги (LF) не продовжуються
b.api = None
# ліміти: не більше L1_MAX лонгів; лонги не забирають місця в шортів; позиція користувача не чіпається
f, st, b = mk(); st["l1_on"] = True
for i in range(9): f.px["L%dUSDT" % i] = 1.0
f.pos["L8USDT"] = (3.0, 1.0)
gs = [l1sig("L%dUSDT" % i, 1.0) for i in range(9)]; b.on_l1(gs)
assert sum(1 for p in st["open"] if p["side"] == "L") == 8 and gs[8]["skip"] == "максимум лонгів L1", [g.get("skip") for g in gs]
f2 = [l1sig("L8USDT", 1.0)]; st["open"].pop(); b.on_l1(f2); assert f2[0]["skip"] == "позиція користувача", f2
f.px["SHRTUSDT"] = 1.0; b.on_signals([sig("SHRTUSDT", 1.0)], REG); assert [q["s"] for q in st["pending"]] == ["SHRTUSDT"]            # шорт ставиться, хоч лонгів 5
st["paused"] = True; g = l1sig("PAUSEUSDT", 1.0); f.px["PAUSEUSDT"] = 1.0; b.on_l1([g]); assert g["skip"] == "пауза (команда /stop)"
# умова зупинки L1 (з 24.12.2026): лише просадка від піку закритих угод $1,700; «20 угод із середнім < 0» більше не вимикає
f, st, b = mk(); assert B.L1["kill_usd"] == 1700 and "kill_n" not in B.L1
open(B.TRADES, "w").write("".join(json.dumps({"s": "Z", "tags": ["L1"], "net_usd": -5, "net_pct": -1.0, "mode": B.MODE}) + "\n" for _ in range(25)))
b.autodisable(); assert not st["off"].get("L1"), st["off"]                                                                       # 25 угод із середнім −1%: просадка лише $125
f, st, b = mk(); open(B.TRADES, "w").write("".join(json.dumps({"s": "Z", "tags": ["L1"], "net_usd": v, "net_pct": v / 5, "mode": B.MODE}) + "\n" for v in [600] + [-160] * 10))
b.autodisable(); assert not st["off"].get("L1"), st["off"]                                                                       # пік +600, просадка $1,600: ще не межа
open(B.TRADES, "a").write(json.dumps({"s": "Z", "tags": ["L1"], "net_usd": -160, "net_pct": -32.0, "mode": B.MODE}) + "\n")
b.autodisable(); assert st["off"]["L1"] and "просадка від піку $1760" in msgs[-1] and "/l1" in msgs[-1], msgs[-1]                # просадка $1,760 при сумі лише −$1,160
g = l1sig("OFFUSDT", 1.0); st["l1_on"] = True; f.px["OFFUSDT"] = 1.0; b.on_l1([g]); assert g["skip"] == "сетап L1 вимкнено"
open(B.TRADES, "w").write("")
assert "Лонг L1" in b.status(); json.loads(json.dumps(st))
f.upnl = lambda: {p["s"]: 5.0 for p in st["open"]} or {"XUSDT": 0.0}; t_ = b.status(); assert "Шорти v2" in t_ and "Відкриті позиції зараз: %+.2f$" % (5.0 * len(st["open"])) in t_ and "РАЗОМ із закритими" in t_, t_   # /status: підсумок із відкритими (15.12.2026)
del f.upnl
# лімітку-тейк скасували вручну — бот ставить захист заново
f, st, b = mk(); st["l1_on"] = True; f.px["RETPUSDT"] = 1.0; b.on_l1([l1sig("RETPUSDT", 1.0)]); o1 = st["open"][0]["tp_oid"]
f.orders[o1]["status"] = "CANCELED"; st["open"][0]["tp_chk"] = 0; b.tick(); b.tick()
o2 = st["open"][0]["tp_oid"]; assert o2 != o1 and f.orders[o2]["status"] == "NEW" and len(f.prot["RETPUSDT"]) == 1, (o1, o2, f.prot)
print("лонг L1 (вхід, стоп, тейк, час, ліміти, зупинка): ок")

# ---- скан L1 на підставних годинних даних
class L1Api:
    def __init__(self, series, supply): self.series, self.supply = series, supply
    def pub(self, path, **p):
        H = 3600_000; t0 = (B.now() // H) * H; c = self.series[p["symbol"]]; n = len(c)
        if path == "/fapi/v1/klines":
            rows = [[t0 - (n - i) * H, x, x * 1.005, x * 0.995, x, 0, t0 - (n - i - 1) * H - 1] for i, x in enumerate(c)]
            if "endTime" in p: rows = [r for r in rows if r[0] <= p["endTime"]]
            return rows[-p["limit"]:]
        if path == "/futures/data/openInterestHist":
            a, sp = self.supply[p["symbol"]]; m = p["limit"]
            return [{"timestamp": t0 - (m - 1 - i) * H, "sumOpenInterest": str(a * (0.8 + 0.2 * i / (m - 1))), "CMCCirculatingSupply": str(sp)} for i in range(m)]
        raise AssertionError(path)
import math as _m
N = 2600; steady = [1.0 * _m.exp(_m.log(2.2) * i / (N - 1)) for i in range(N)]                       # рівний ріст x2.2 за ~108 днів
pumped = list(steady); pumped[N - 700:] = [x * 2.0 for x in pumped[N - 700:]]                       # стрибок x2 за годину ~29 днів тому
flat = [1.0] * N
ser = {"GOODUSDT": steady, "PUMPDUSDT": pumped, "LOWOIUSDT": steady, "FLATLUSDT": flat}
sup = {"GOODUSDT": (450, 1000), "PUMPDUSDT": (450, 1000), "LOWOIUSDT": (300, 1000), "FLATLUSDT": (450, 1000), "BROKENUSDT": (300000, 1000)}   # поріг OI/кап. 0.40: 0.30 уже не проходить
ser["BROKENUSDT"] = steady                                                                                          # OI у 300 разів більший за капіталізацію — зламані дані
inf = {s: {"tick": "0.0001", "step": "1", "min_notional": 5, "delist": False} for s in ser}
dk = {s: [[0, x, x, x * 0.99, x] for x in c[-2160::24]] for s, c in ser.items()}
tk = {s: {"lastPrice": str(c[-1]), "quoteVolume": "9000000"} for s, c in ser.items()}
B.l1_scan(L1Api(ser, sup), list(ser), dk, tk, inf)
assert [g["s"] for g in B.L1S] == ["GOODUSDT"] and abs(B.L1S[0]["om"] - 0.45) < 1e-9 and B.L1["om"] == 0.4 and B.L1S[0]["lo90r"] >= 0.865 and B.L1S[0]["mp"] < 0.2, B.L1S
# плече шортів: за замовчуванням LEVERAGE (2), після /lev3 — 3 для нових шортів; L1 лишається на своєму плечі
f, st, b = mk(); b.on_signals([sig("LVAUSDT", 1.0)], {"shorts_on": True}); assert f.levs["LVAUSDT"] == B.LEV == 2, f.levs
out = []; B.command("/lev3", st, b, out.append); assert st["lev"] == 3 and "3x" in out[0] and "$%.0f" % (B.TRADE_USD / 3) in out[0], out
b.on_signals([sig("LVBUSDT", 1.0)], {"shorts_on": True}); assert f.levs["LVBUSDT"] == 3 and "плече нових шортів 3x" in b.status() and json.loads(b.report()["status.json"])["lev"] == 3, f.levs
st["l1_on"] = True; b.on_l1([l1sig("LVLUSDT", 1.0)]); assert f.levs.get("LVLUSDT") == B.L1["lev"] == 2, f.levs
print("скан L1: ок", B.L1S[0]["s"], B.L1S[0]["om"], B.L1S[0]["lo90r"], B.L1S[0]["mp"], B.L1S[0]["liq"])
# теплова карта: рівна ціна й ріст OI -> зверху і знизу порівну; провал знімає лонг-рівні знизу; сплеск угору знімає шорт-рівні
H = 3600_000; T0 = (B.now() // H) * H
def kk(lows=None, highs=None):
    n = 200; lows = lows or {}; highs = highs or {}
    return [[T0 - (n - i) * H, 1, highs.get(i, 1.0), lows.get(i, 1.0), 1.0, 0, T0 - (n - i - 1) * H - 1] for i in range(n)]
oi = [{"timestamp": T0 - (200 - i - 1) * H, "sumOpenInterest": str(1000 + i)} for i in range(200)]
assert abs(B.liq_ratio(kk(), oi)[2] - 1.0) < 1e-6
assert abs(B.liq_ratio(kk(lows={199: 0.95}), oi)[2] - 3.0) < 1e-6                     # 0.964 і 0.982 вибито, лишився 0.91
assert abs(B.liq_ratio(kk(highs={199: 1.05}), oi)[2] - 1 / 3) < 1e-6                  # 1.018 і 1.036 вибито — фільтр відкине (< 0.39)
print("теплова карта ліквідацій: ок")

# ---- лонг L1: позначка Monitoring і делістинг під час угоди
assert B.asset_of("1000PEPEUSDT") == "PEPE" and B.asset_of("1MBABYDOGEUSDT") == "BABYDOGE" and B.asset_of("IOTXUSDT") == "IOTX"
f, st, b = mk(); st["l1_on"] = True; f.px.update(MONIUSDT=1.0, OKMUSDT=1.0)
import os as _os2
_os2.environ["BINANCE_KEY"] = "test"; st["mon"] = {"t": B.now(), "assets": ["MONI"]}
g1, g2 = l1sig("MONIUSDT", 1.0), l1sig("OKMUSDT", 1.0); b.on_l1([g1, g2])
assert g1["skip"] == "позначка Binance Monitoring" and g2.get("taken"), (g1, g2)
_real_api = B.Api
class _BadApi:
    def __init__(self, *a): pass
    def pub(self, *a, **k): raise B.ApiError(-2015, "no")
B.Api = _BadApi; st["mon"] = {"t": B.now() - 30 * 3600_000, "assets": []}; f.px["NOLISTUSDT"] = 1.0
g3 = l1sig("NOLISTUSDT", 1.0); b.on_l1([g3]); assert g3["skip"] == "немає списку Monitoring", g3                                     # списку немає понад добу — не входимо
B.Api = _real_api; del _os2.environ["BINANCE_KEY"]
B.DELIST[:] = [("OKMUSDT", 1.0, B.now() + 5 * 86400_000)]; f.px["OKMUSDT"] = 0.95; b.tick(); b.tick()
rec = json.loads(open(B.TRADES).read().strip().splitlines()[-1]); assert rec["s"] == "OKMUSDT" and rec["reason"] == "оголошено делістинг" and f.pos["OKMUSDT"][0] == 0, rec
B.DELIST[:] = []
print("лонг L1: Monitoring і делістинг під час угоди: ок")

# ---- шорт швидкого сплеску SQ: потік цін -> епізод -> вхід лише для швидкого сплеску з OI, що не виріс
H = 3600_000; SQH = B.now() // H - 5                      # година сплеску (у минулому, щоб «сьогодні» в денному ліміті не заважало)
class SqApi:
    def __init__(self): self.oi = {}; self.mh = {}
    def pub(self, path, **p):
        if path == "/futures/data/openInterestHist":
            a, b2 = self.oi.get(p["symbol"], (1000.0, 1010.0))
            return [{"timestamp": SQH * H - 300_000, "sumOpenInterest": str(a)}, {"timestamp": SQH * H + 600_000, "sumOpenInterest": str(b2)}]
        if path == "/fapi/v1/klines":
            return [[0, "0", str(self.mh.get(p["symbol"], 0)), "0", "0"]]
        raise AssertionError(path)
f, st, b = mk(); api = SqApi(); sw = B.SpikeWatch(api, b)
names = ["SQ%sUSDT" % c for c in "ABCDEFGHIJ"]
sw.info = {s: {"tick": "0.0001", "step": "1", "min_notional": 5, "delist": False, "onboard": 0} for s in names}
def run(seq, t0=SQH * H):
    """seq: [(секунд від початку години, {монета: ціна})]; перед цим — ціна 1.0 в кінці попередньої години."""
    sw.step({s: 1.0 for s in names}, t0 - 2000); out = []
    for sec, pr in seq:
        for s, px in pr.items(): f.px[s] = px
        out += sw.step(pr, t0 + sec * 1000)
    return out
run([(5, {"SQAUSDT": 1.0})]); assert sw.base["SQAUSDT"] == (SQH, 1.0), sw.base
# не ввімкнено: кандидат є в журналі з причиною, угоди немає
run([(60, {"SQAUSDT": 1.3}), (600, {"SQAUSDT": 1.65})]); assert not st["open"] and st["sq_last"][-1]["skip"].startswith("шорт сплесків не ввімкнено"), st["sq_last"]
# увімкнено: швидкий сплеск (9 хв від +25% до +65%), OI +1% -> шорт $50, маржа 1.6x, стоп +150%, тейк ліміткою на 1.3
st["sq_on"] = True; run([(60, {"SQBUSDT": 1.3}), (600, {"SQBUSDT": 1.65})]); p = st["open"][0]
assert p["tags"] == ["SQ"] and p["qty"] == 30 and abs(p["entry"] - 1.65) < 1e-9 and abs(p["stop"] - 4.125) < 1e-9 and abs(p["tp"] - 1.3) < 1e-9, p
assert ("prepare", "SQBUSDT") in f.log and ("short", "SQBUSDT", 30.0) in f.log and ("margin", "SQBUSDT", 29.7) in f.log, f.log
tpo = f.orders[p["tp_oid"]]; assert tpo["close"] and tpo["side"] == "BUY" and abs(tpo["price"] - 1.3) < 1e-9 and f.prot["SQBUSDT"]["STOP_MARKET"][3] == "BUY", (tpo, f.prot)
assert "Шорт сплеску SQBUSDT" in msgs[-1] and abs(st["sq_last"][-1]["oi_sq"] - 0.01) < 1e-9, msgs[-1]
assert b.can_enter() is None                                                          # SQ не забирає місця в основних шортів
f.px["SQBUSDT"] = 1.29; b.tick(); assert not st["open"], st["open"]                     # тейк: повернення до +30% від бази
rec = json.loads(open(B.TRADES).read().strip().splitlines()[-1]); assert rec["tags"] == ["SQ"] and 20 < rec["net_pct"] < 22 and rec["sig"]["dur"] == 9.0, rec
# повільний сплеск (26 хв) — не беремо; OI виріс на 10% — не беремо; ціна втекла понад +100% — не беремо
n0 = len(st["sq_last"]); run([(60, {"SQCUSDT": 1.3}), (60 + 26 * 60, {"SQCUSDT": 1.65})]); assert len(st["sq_last"]) == n0 and not st["open"]
api.oi["SQDUSDT"] = (1000.0, 1100.0); run([(60, {"SQDUSDT": 1.3}), (300, {"SQDUSDT": 1.7})]); assert st["sq_last"][-1]["skip"] == "OI виріс на 10%" and not st["open"], st["sq_last"][-1]
run([(60, {"SQEUSDT": 1.3}), (120, {"SQEUSDT": 2.1})]); assert st["sq_last"][-1]["skip"] == "ціна вже втекла" and not st["open"]
# голка між опитуваннями: максимум хвилини 1.62, а остання ціна вже 1.35 — сплеск згас, не беремо; якщо 1.5 — беремо по 1.5
api.mh["SQFUSDT"] = 1.62; run([(60, {"SQFUSDT": 1.3}), (120, {"SQFUSDT": 1.35})]); assert st["sq_last"][-1]["skip"] == "сплеск уже згас", st["sq_last"][-1]
api.mh["SQGUSDT"] = 1.62; run([(60, {"SQGUSDT": 1.3}), (120, {"SQGUSDT": 1.5})]); assert st["sq_last"][-1].get("taken") and st["open"][-1]["s"] == "SQGUSDT"
# не більше 2 одночасно; повторний сплеск у тій самій монеті протягом 72 год — ігнорується
run([(60, {"SQHUSDT": 1.3}), (300, {"SQHUSDT": 1.7})]); run([(60, {"SQIUSDT": 1.3}), (300, {"SQIUSDT": 1.7})])
assert [p["s"] for p in st["open"]] == ["SQGUSDT", "SQHUSDT"] and st["sq_last"][-1]["skip"] == "максимум угод SQ", st["sq_last"][-1]
n0 = len(st["sq_last"]); run([(60, {"SQBUSDT": 1.3}), (300, {"SQBUSDT": 1.7})], SQH * H + 3 * H); assert len(st["sq_last"]) == n0
# дві угоди до стопу (+150%) -> SQ вимикається сам
f.px.update(SQGUSDT=3.8, SQHUSDT=4.3); b.tick(); b.tick(); assert not st["open"] and st["off"].get("SQ"), (st["open"], st["off"])
assert "SQ вимкнено" in msgs[-1] or any("SQ вимкнено" in m for m in msgs[-3:]), msgs[-3:]
run([(60, {"SQJUSDT": 1.3}), (300, {"SQJUSDT": 1.7})]); assert st["sq_last"][-1]["skip"] == "SQ вимкнено умовою зупинки"
assert "Шорт сплесків SQ" in b.status(); json.loads(json.dumps(st)); json.loads(b.report()["status.json"])
# біржа не додала маржу -> позицію одразу закрито (без маржі ліквідація була б раніше за стоп)
f, st, b = mk(); st["sq_on"] = True; f.fail_margin = True; sw = B.SpikeWatch(api, b); sw.info = {"SQMUSDT": {"tick": "0.0001", "step": "1", "min_notional": 5, "delist": False, "onboard": 0}}
names = ["SQMUSDT"]; run([(60, {"SQMUSDT": 1.3}), (300, {"SQMUSDT": 1.7})]); b.tick()
assert not st["open"] and f.pos["SQMUSDT"][0] == 0 and st["sq_last"][-1]["skip"] == "маржу не додано", (st["open"], f.pos)
# холостий брокер: тейк-лімітка шорту (BUY) виконується, коли ціна опускається до неї
class PxApi:
    def __init__(self): self.v = 1.65
    def pub(self, path, **p): return {"price": str(self.v)}
pa = PxApi(); dst = {}; db = B.DryBroker(pa, dst); db.market_short("DRYUSDT", 10); oid = db.limit_close("DRYUSDT", 10, 1.3, "BUY")
assert db.positions() == {"DRYUSDT": -10.0}; pa.v = 1.29; assert db.positions() == {} and dst["dry"]["pos"]["DRYUSDT"]["net"] > 3, dst
print("шорт сплесків SQ (епізод, швидкість, OI, голка, ліміти, стоп, зупинка, маржа): ок")

# ---- лонг LF наживо на малі гроші (11.12.2026): /lf, $150 без плеча, стоп 50%, тейк +100%, свої ліміти; одна монета — одна позиція
def lfsig(s, px, **kw): return dict(dict(s=s, px=px, tick="0.0001", step="1", min_notional=5, oiusd=2.5e6, cap=3e7, fsum7=0.4), **kw)
B.DIL.update(chk=B.now(), t=B.now(), g={})                                    # файл розмивання «є і свіжий», монет у ньому немає → фільтр нікого не зупиняє
f, st, b = mk(); f.px["LFAUSDT"] = 1.0
g = lfsig("LFAUSDT", 1.0); b.on_lf([g]); assert not st["open"] and g["skip"].startswith("лонг LF не ввімкнено"), g              # без /lf нічого
st["lf_on"] = True; g = lfsig("LFAUSDT", 1.0); b.on_lf([g]); p = st["open"][0]
assert g.get("taken") and p["side"] == "L" and p["tags"] == ["LF"] and p["qty"] == 150 and abs(p["stop"] - 0.5) < 1e-9 and abs(p["tp"] - 2.0) < 1e-9 and p["hold_h"] == 720, p
assert f.levs.get("LFAUSDT") == 1 and f.prot["LFAUSDT"]["STOP_MARKET"][3] == "SELL" and ("buy", "LFAUSDT", 150.0) in f.log, (f.levs, f.log)   # без плеча
g = lfsig("LFAUSDT", 1.0); b.on_lf([g]); assert g["skip"] == "уже в роботі", g
f.px["LFAUSDT"] = 0.49; b.tick(); rec = json.loads(open(B.TRADES).read().strip().splitlines()[-1])
assert not st["open"] and rec["tags"] == ["LF"] and rec["net_pct"] < -49 and rec["sig"].get("fsum7") == 0.4, rec                 # стоп 50%
st["day_pnl"] = 0.0; f.px["LFAUSDT"] = 1.0; g = lfsig("LFAUSDT", 1.0); b.on_lf([g]); assert g["skip"] == "перерва LF по монеті", g                     # 7 діб по монеті
# ліміт LF_MAX; LF не займає місця L1 і навпаки; монета з L1 чи шортом — пропуск
f, st, b = mk(); st["lf_on"] = True; st["l1_on"] = True
for i in range(18): f.px["F%dUSDT" % i] = 1.0
gs = [lfsig("F%dUSDT" % i, 1.0) for i in range(18)]; b.on_lf(gs)
assert sum(1 for x in st["open"] if x["tags"] == ["LF"]) == B.LF["max"] == 16 and gs[16]["skip"] == "максимум лонгів LF", [g.get("skip") for g in gs]   # 16 місць (рішення 18.12.2026; було 12)
f.px["L1AUSDT"] = 1.0; g1 = l1sig("L1AUSDT", 1.0); b.on_l1([g1]); assert g1.get("taken"), g1                                      # шість LF не заважають L1
g = l1sig("F0USDT", 1.0); b.on_l1([g]); assert g["skip"] == "уже в роботі", g                                                   # монету тримає LF — L1 не входить
st["open"] = [x for x in st["open"] if x["tags"] != ["LF"] or x["s"] == "F0USDT"]
g = lfsig("L1AUSDT", 1.0); b.on_lf([g]); assert g["skip"] == "уже в роботі", g                                                  # монету тримає L1 — LF не входить
assert sum(1 for x in st["open"] if "L1" in x["tags"]) == 1
# умова зупинки LF (з 24.12.2026): лише просадка від піку закритих угод $1,100
f, st, b = mk(); st["lf_on"] = True; assert B.LF["kill_usd"] == 1100 and "kill_n" not in B.LF
open(B.TRADES, "w").write("".join(json.dumps({"s": "X%dUSDT" % i, "tags": ["LF"], "net_usd": -76.0, "net_pct": -50.6, "mode": B.MODE}) + "\n" for i in range(14)))
b.autodisable(); assert not st["off"].get("LF"), st["off"]                                                                       # 14 стопів поспіль, −$1,064: середнє < 0, але межа — просадка $1,100
open(B.TRADES, "a").write(json.dumps({"s": "X14USDT", "tags": ["LF"], "net_usd": -76.0, "net_pct": -50.6, "mode": B.MODE}) + "\n")
b.autodisable(); assert st["off"].get("LF") and "просадка від піку $1140" in msgs[-1], (st["off"], msgs[-1])                    # −$1,140: зупинка
f.px["KILLUSDT"] = 1.0; g = lfsig("KILLUSDT", 1.0); b.on_lf([g]); assert g["skip"] == "LF вимкнено умовою зупинки", g
open(B.TRADES, "w").close()
# n3_job передає сигнали LF у живий модуль разом з кроком ціни й кількості
f, st, b = mk(); st["lf_on"] = True; f.px["JOBUSDT"] = 2.0
B.SCAN.clear(); B.SCAN.update(info={"JOBUSDT": {"tick": "0.0001", "step": "1", "min_notional": 5.0}})
B.n3_job(None, st, b.lock, lambda m: None, scan_fn=lambda api: [("LF", "JOBUSDT", 2.0, {"oiusd": 1e6, "cap": 2e7, "fsum7": 0.3}), ("CR", "JOBUSDT", 2.0, {"crowd": 3.0})], delay=0, live_fn=b.on_lf)
lv = [x for x in st["open"] if x["tags"] == ["LF"]]; assert len(lv) == 1 and lv[0]["s"] == "JOBUSDT" and lv[0]["qty"] == 75 and st["last_lf"][0]["taken"], (st["open"], st.get("last_lf"))
assert any(x["rule"] == "LF" for x in st["paper"]["items"]) and any(x["rule"] == "CR" for x in st["paper"]["items"])            # папір іде паралельно
# фільтр розмивання (DIL): >= 10.9% за 90 діб → не входимо; менше → входимо; монети немає у файлі → входимо; файла немає або він старий → не входимо
f, st, b = mk(); st["lf_on"] = True; f.px.update(DILAUSDT=1.0, DILBUSDT=1.0, DILCUSDT=1.0, DILDUSDT=1.0)
B.DIL.update(chk=B.now(), t=B.now(), g={"DILAUSDT": 0.25, "DILBUSDT": 0.05})
ga, gb, gc = lfsig("DILAUSDT", 1.0), lfsig("DILBUSDT", 1.0), lfsig("DILCUSDT", 1.0); b.on_lf([ga, gb, gc])
assert ga["skip"] == "розмивання за 90 діб +25%" and gb.get("taken") and gc.get("taken") and gb["dil90"] == 0.05, (ga, gb, gc)
assert [x["sig"].get("dil90") for x in st["open"]] == [0.05, None], st["open"]
B.DIL.update(chk=B.now(), t=B.now() - 80 * 3600_000); gd = lfsig("DILDUSDT", 1.0); b.on_lf([gd]); assert gd["skip"] == "немає даних про розмивання", gd      # файл старший за 3 доби
B.DIL.update(chk=B.now(), t=B.now(), g={}); old = B.LF["dil90"]; B.LF["dil90"] = 0.0; B.DIL.update(g=None); gd = lfsig("DILDUSDT", 1.0); b.on_lf([gd]); assert gd.get("taken"), gd; B.LF["dil90"] = old   # фільтр вимкнено → файл не потрібен
B.DIL.update(chk=B.now(), t=B.now(), g={})
# ---- шорт PS наживо (18.12.2026): /ps, $300 без плеча, стоп 50%, тейк 15% ліміткою, 14 діб, до 10 місць; одна монета — одна позиція; зупинка −$1,000 або 12 угод із середнім < 0
def pssig(s, px, **kw): return dict(dict(s=s, px=px, tick="0.0001", step="1", min_notional=5, dtop24=0.3, snet24=-0.05, pumps=4, oiusd=6e6, cap=5e7), **kw)
f, st, b = mk(); msgs_ps = []; b.tg = msgs_ps.append; f.px["PSAUSDT"] = 2.0
g = pssig("PSAUSDT", 2.0); b.on_ps([g]); assert not st["open"] and g["skip"].startswith("шорт PS не ввімкнено"), g                # без /ps нічого
st["ps_on"] = True; g = pssig("PSAUSDT", 2.0); b.on_ps([g]); p = st["open"][0]
assert g.get("taken") and p["side"] == "S" and p["tags"] == ["PS"] and p["qty"] == 150 and abs(p["usd"] - 300) < 1e-9 and abs(p["stop"] - 3.0) < 1e-9 and abs(p["tp"] - 1.7) < 1e-9 and p["hold_h"] == 336, p
assert f.levs.get("PSAUSDT") == 1 and ("short", "PSAUSDT", 150.0) in f.log and f.prot["PSAUSDT"]["STOP_MARKET"][3] == "BUY" and abs(f.prot["PSAUSDT"]["STOP_MARKET"][0] - 3.0) < 1e-9, (f.levs, f.log, f.prot)   # без плеча, стоп на купівлю
tpo = f.orders[p["tp_oid"]]; assert tpo["close"] and tpo["side"] == "BUY" and abs(tpo["price"] - 1.7) < 1e-9, tpo                 # тейк 15% — лімітка на купівлю
assert "Шорт PS PSAUSDT відкрито" in msgs_ps[-1] and "пампів за 90 днів 4" in msgs_ps[-1] and "без плеча" in msgs_ps[-1], msgs_ps[-1]
g = pssig("PSAUSDT", 2.0); b.on_ps([g]); assert g["skip"] == "уже в роботі", g
assert b.can_enter() is None                                                          # PS не забирає місця в шортів v2
f.px["PSAUSDT"] = 1.69; b.tick(); rec = json.loads(open(B.TRADES).read().strip().splitlines()[-1])
assert not st["open"] and rec["tags"] == ["PS"] and 14 < rec["net_pct"] < 16 and rec["sig"].get("pumps") == 4 and rec["sig"].get("dtop24") == 0.3, rec    # тейк 15%
assert "шорт PS PSAUSDT закрито" in msgs_ps[-1], msgs_ps[-1]
g = pssig("PSAUSDT", 2.0); f.px["PSAUSDT"] = 2.0; b.on_ps([g]); assert g["skip"] == "перерва PS по монеті", g                     # 7 діб по монеті
f.px["PSBUSDT"] = 1.0; g = pssig("PSBUSDT", 1.0); b.on_ps([g]); p = st["open"][0]; f.px["PSBUSDT"] = 1.51; b.tick(); rec = json.loads(open(B.TRADES).read().strip().splitlines()[-1])
assert not st["open"] and rec["tags"] == ["PS"] and -52 < rec["net_pct"] < -49, rec                                                # стоп 50%
f.px["PSCUSDT"] = 1.0; st["day_pnl"] = 0.0; g = pssig("PSCUSDT", 1.0); b.on_ps([g]); p = st["open"][0]; p["t_open"] -= 337 * 3600_000; f.px["PSCUSDT"] = 0.95; b.tick(); b.tick()
rec = json.loads(open(B.TRADES).read().strip().splitlines()[-1]); assert not st["open"] and rec["reason"] == "час" and 4 < rec["net_pct"] < 6, rec      # 14 діб минуло — закриття за часом
# ліміт PS_MAX = 10; монета з L1 чи LF — пропуск; PS не займає місця LF
f, st, b = mk(); st["ps_on"] = True; st["lf_on"] = True
for i in range(12): f.px["P%dUSDT" % i] = 1.0
gs = [pssig("P%dUSDT" % i, 1.0) for i in range(12)]; b.on_ps(gs)
assert sum(1 for x in st["open"] if x["tags"] == ["PS"]) == B.PSL["max"] == 10 and gs[10]["skip"] == "максимум шортів PS" and B.PSL["usd"] == 300, [g.get("skip") for g in gs]
f.px["LFZUSDT"] = 1.0; gl = lfsig("LFZUSDT", 1.0); b.on_lf([gl]); assert gl.get("taken"), gl
g = pssig("LFZUSDT", 1.0); st["open"] = [x for x in st["open"] if x["s"] in ("LFZUSDT", "P0USDT")]; b.on_ps([g]); assert g["skip"] == "уже в роботі", g
g = lfsig("P0USDT", 1.0); b.on_lf([g]); assert g["skip"] == "уже в роботі", g
assert "Шорт PS: увімкнено, відкрито 1 з 10 по $300" in b.status() and "шорт PS P0USDT" in b.status(); rp = json.loads(b.report()["status.json"]); assert rp["ps"]["on"] and rp["ps"]["max"] == 10 and rp["ps"]["kill_usd"] == 1000, rp["ps"]
# умова зупинки PS (з 24.12.2026): лише просадка від піку закритих угод (у тестах $1,000; у бота $1,800); «12 угод із середнім < 0» більше не вимикає
f, st, b = mk(); st["ps_on"] = True; assert B.PSL["kill_usd"] == 1000 and "kill_n" not in B.PSL
open(B.TRADES, "w").write("".join(json.dumps({"s": "Y%dUSDT" % i, "tags": ["PS"], "net_usd": -152.0, "net_pct": -50.6, "mode": B.MODE}) + "\n" for i in range(6)))
b.autodisable(); assert not st["off"].get("PS"), st["off"]                                                                       # −$912: ще не поріг
open(B.TRADES, "a").write(json.dumps({"s": "Y6USDT", "tags": ["PS"], "net_usd": -152.0, "net_pct": -50.6, "mode": B.MODE}) + "\n")
b.autodisable(); assert st["off"].get("PS") and not st["off"].get("LF"), st["off"]                                               # −$1,064: зупинка PS, інших не зачіпає
f.px["KILLPUSDT"] = 1.0; g = pssig("KILLPUSDT", 1.0); b.on_ps([g]); assert g["skip"] == "PS вимкнено умовою зупинки", g
f, st, b = mk(); st["ps_on"] = True
open(B.TRADES, "w").write("".join(json.dumps({"s": "Z%dUSDT" % i, "tags": ["PS"], "net_usd": (45.0 if i < 5 else -40.0), "net_pct": (15.0 if i < 5 else -13.3), "mode": B.MODE}) + "\n" for i in range(12)))
b.autodisable(); assert not st["off"].get("PS"), st["off"]                                                                       # 12 угод із середнім < 0 (сума −$55): тепер НЕ зупинка
open(B.TRADES, "w").write("".join(json.dumps({"s": "W%dUSDT" % i, "tags": ["PS"], "net_usd": v, "net_pct": v / 3, "mode": B.MODE}) + "\n" for i, v in enumerate([500] + [-152] * 6)))
b.autodisable(); assert not st["off"].get("PS"), st["off"]                                                                       # пік +500, просадка $912
open(B.TRADES, "a").write(json.dumps({"s": "W9USDT", "tags": ["PS"], "net_usd": -152.0, "net_pct": -50.6, "mode": B.MODE}) + "\n")
b.autodisable(); assert st["off"].get("PS") and "просадка від піку $1064" in msgs[-1] and "разом -564$" in msgs[-1], msgs[-1]   # просадка від піку $1,064 при сумі −$564: зупинка
open(B.TRADES, "w").close()
# n3_job передає сигнали PS у живий модуль; папір PS іде паралельно; без /ps — лише папір
f, st, b = mk(); st["ps_on"] = True; f.px["JPSUSDT"] = 3.0
B.SCAN.clear(); B.SCAN.update(info={"JPSUSDT": {"tick": "0.0001", "step": "1", "min_notional": 5.0}})
B.n3_job(None, st, b.lock, lambda m: None, scan_fn=lambda api: [("PS", "JPSUSDT", 3.0, {"dtop24": 0.3, "snet24": -0.05, "pumps": 3, "oiusd": 5e6, "cap": 4e7})], delay=0, live_fn=b.on_lf, live_ps=b.on_ps)
lv = [x for x in st["open"] if x["tags"] == ["PS"]]; assert len(lv) == 1 and lv[0]["s"] == "JPSUSDT" and lv[0]["qty"] == 100 and st["last_ps"][0]["taken"] and st["last_ps"][0]["pumps"] == 3, (st["open"], st.get("last_ps"))
assert any(x["rule"] == "PS" for x in st["paper"]["items"])
f, st, b = mk(); f.px["JPSUSDT"] = 3.0
B.n3_job(None, st, b.lock, lambda m: None, scan_fn=lambda api: [("PS", "JPSUSDT", 3.0, {"dtop24": 0.3, "snet24": -0.05, "pumps": 3})], delay=0, live_fn=b.on_lf, live_ps=b.on_ps)
assert not st["open"] and st["last_ps"][0]["skip"].startswith("шорт PS не ввімкнено") and any(x["rule"] == "PS" for x in st["paper"]["items"])
print("шорт PS наживо (вмикання, без плеча, стоп 50%, тейк 15%, час, ліміти, одна монета — одна позиція, зупинка, зв'язок із N3): ок")
m3 = B.n3_ps_text({"s": "MARSUSDT", "entry": 0.04002, "sig": {"pumps": 3, "dtop24": 0.33, "snet24": -0.0584}}); assert "угода після третього пампу" in m3 and "MARSUSDT" in m3 and "-5.8%" in m3 and "без грошей" in m3, m3
assert "угода після 10 пампів" in B.n3_ps_text({"s": "NILUSDT", "entry": 0.03675, "sig": {"pumps": 10, "dtop24": 0.409, "snet24": -0.0485}})                              # повідомлення про паперовий PS
class MapApi:                                                                                                                      # /map: живий стан монети й зони ліквідацій (13.12.2026)
    def pub(self, path, **p):
        H = 3600_000; t0 = 1_797_000_000_000 // H * H
        if path == "/fapi/v1/klines":
            return [[t0 + j * H, "1", str(1.0 + 0.001 * j + 0.02), str(1.0 + 0.001 * j - 0.02), str(1.0 + 0.001 * j), "0", t0 + (j + 1) * H - 1] for j in range(200)]
        if path == "/futures/data/openInterestHist":
            return [{"timestamp": t0 + (j + 1) * H, "sumOpenInterest": str(1e6 + 5e3 * j), "CMCCirculatingSupply": "1e7"} for j in range(200)]
        if path == "/fapi/v1/premiumIndex": return {"lastFundingRate": "-0.0002"}
        return [{"longShortRatio": "1.95"}]
mt = B.map_text(MapApi(), "syn"); assert mt.startswith("🗺 SYNUSDT: ціна") and "ШОРТИ вище ціни" in mt and "ЛОНГИ нижче ціни" in mt and "OI/кап 0.20" in mt and "Фандинг -0.020%" in mt and "відношення" in mt, mt
assert "Напиши монету" in B.map_text(MapApi(), "") and "замало даних" in B.map_text(type("E", (), {"pub": lambda self, path, **p: []})(), "xxx")
_aj = B.analog_job; B.analog_job = lambda sym, now, send: (send("📜 " + sym), B.MHIST_T.pop(sym, None))                # фонова історія — заглушка (без мережі)
sent = []; B.command("/map syn", {}, type("Bt", (), {"api": MapApi()})(), sent.append)
for _ in range(100):
    if len(sent) >= 2:
        break
    time.sleep(0.02)
assert len(sent) == 2 and "SYNUSDT" in sent[0] and sent[1] == "📜 SYNUSDT" and "SYNUSDT" not in B.MHIST_T, sent
B.analog_job = _aj
class BorApi:                                                                                                                      # /borrowhist: історія ставок позики (13.12.2026), лише читання
    def __init__(self): self.n = 0
    def get(self, path, **p):
        assert path == "/sapi/v1/margin/interestRateHistory" and p["endTime"] - p["startTime"] <= 30 * 86400_000; self.n += 1
        if p["asset"] == "NOPE": return []
        if p["asset"] == "ERR": raise B.ApiError(-3045, "no")
        d0 = p["startTime"] // 86400_000
        return [{"asset": p["asset"], "dailyInterestRate": "0.0002" if (d0 + j) % 60 < 30 else "0.0005", "timestamp": (d0 + j) * 86400_000, "vipLevel": 0} for j in range(3)]
got = {}; said = []; ba = BorApi(); B.borrow_hist_job(said.append, ["AAA", "NOPE", "ERR"], ba, got.update, t_from=B.now() - 95 * 86400_000, pause=0)
bh = json.loads(got["data/borrow_hist.json"]); assert set(bh["rates"]) == {"AAA"} and bh["rates"]["AAA"]["n"] >= 9 and len(bh["rates"]["AAA"]["ch"]) >= 1 and bh["done"] == 3 and "1 із 3" in said[-1] and ba.n >= 8, (bh, said)
assert B.borrow_pack([(1, .1), (2, .1), (3, .2), (4, .2), (5, .1)]) == {"ch": [[1, .1], [3, .2], [5, .1]], "last": 5, "n": 5} and B.borrow_pack([]) is None
said = []; B.borrow_hist_job(said.append, ["X"], type("Den", (), {"get": lambda self, path, **p: (_ for _ in ()).throw(B.ApiError(-2015, "Invalid API-key, IP, or permissions"))})(), got.update, t_from=B.now() - 10 * 86400_000, pause=0); assert "зупинено" in said[-1]
print("лонг LF наживо (вмикання, без плеча, стоп 50%, ліміти, одна монета — одна позиція, зупинка, зв'язок із N3, фільтр розмивання): ок")

# /map: схожі моменти цієї ж монети з архіву (15.12.2026) — розбір файла дня, кеш, пошук аналогів
import io as _io3, zipfile as _zf3, math as _m3
def _mzip(day, f):
    rows = ["create_time,symbol,sum_open_interest,sum_open_interest_value,count_toptrader_long_short_ratio,sum_toptrader_long_short_ratio,count_long_short_ratio,sum_taker_long_short_vol_ratio"]
    for hh in range(24):
        for mm in (0, 5):
            px, q, cr, tp = f(day * 24 + hh)
            rows.append("%s %02d:%02d:00,XUSDT,%r,%r,1.5,%r,%r,1.0" % (time.strftime("%Y-%m-%d", time.gmtime(day * 86400)), hh, mm, q, q * px, tp, cr))
    b = _io3.BytesIO()
    with _zf3.ZipFile(b, "w") as z:
        z.writestr("XUSDT-metrics.csv", "\n".join(rows) + "\n")
    return b.getvalue()
def _f3(h):                                                    # ціна росте хвилями; раз на 30 діб стан повторюється: OI 2e6, рахунки 0.6, топи 2.0
    spec = (h // 24) % 30 == 10
    return (1.0 + 0.2 * _m3.sin(h / 50.0), 2e6 if spec else 1e6 + 1e5 * _m3.sin(h / 300.0), 0.6 if spec else 1.2 + 0.2 * _m3.sin(h / 70.0), 2.0 if spec else 1.0 + 0.1 * _m3.sin(h / 90.0))
d3 = _mzip(20000, _f3); r3 = B.mhist_day(d3); assert len(r3) == 24 and r3[0][0] == 20000 * 24 and abs(r3[0][1] - _f3(20000 * 24)[0]) < 1e-9 and r3[0][3] == _f3(20000 * 24)[2] and r3[0][4] == _f3(20000 * 24)[3], r3[:2]
_old_sdir = B.SDIR; B.SDIR = tempfile.mkdtemp(); calls3 = []
def _fetch3(url):
    calls3.append(url); day = calendar_timegm3(url)
    return None if day % 50 == 0 else _mzip(day, _f3)                              # кожного 50-го дня в архіві немає
import calendar as _cal3
calendar_timegm3 = lambda url: _cal3.timegm(time.strptime(url[-14:-4], "%Y-%m-%d")) // 86400
clk3 = lambda: 20200 * 86400 + 3600.0
rows3 = B.mhist_load("XUSDT", days=200, fetch=_fetch3, clock=clk3); n3 = len(calls3)
assert n3 == 200 and len(rows3) == 196 * 24 and rows3 == sorted(rows3), (n3, len(rows3))
assert B.mhist_load("XUSDT", days=200, fetch=_fetch3, clock=clk3) == rows3 and len(calls3) == n3, len(calls3) - n3      # кеш: повторно нічого не качає
bad3 = []; _boom3 = lambda url: (bad3.append(url), (_ for _ in ()).throw(RuntimeError("мережа")))[1]
try:
    B.mhist_load("YUSDT", days=200, fetch=_boom3, clock=clk3); raise SystemExit("мало впасти")
except RuntimeError as e:
    assert "недоступний" in str(e) and len(bad3) == 1, (e, len(bad3))                 # архів недоступний: одна спроба, а не 200
now3 = {"s": "XUSDT", "px": 1.0, "oi": 2e6, "sup": 1e7, "crowd": 0.6, "top": 2.0, "r24": None, "oi7": None}
at = B.analog_text("XUSDT", rows3, now3); assert at.startswith("📜 XUSDT") and "Разом:" in at and "Знайшов" in at and "довідка, не сигнал" in at and "Звичайний тиждень" in at, at
assert 3 <= at.count("через день") <= 8, at
assert "схожих моментів майже немає" in B.analog_text("XUSDT", rows3, dict(now3, oi=9e7, crowd=9.0, top=9.0))
assert "замало" in B.analog_text("XUSDT", rows3[:100], now3) and "бракує даних" in B.analog_text("XUSDT", rows3, {"s": "XUSDT", "oi": 2e6})
said3 = []; B.MHIST_T["XUSDT"] = 1; _ml = B.mhist_load; B.mhist_load = lambda sym: rows3; B.analog_job("XUSDT", now3, said3.append); assert said3 and "Разом:" in said3[0] and "XUSDT" not in B.MHIST_T
B.mhist_load = lambda sym: (_ for _ in ()).throw(RuntimeError("архів недоступний")); B.analog_job("XUSDT", now3, said3.append); assert "не вдалося" in said3[-1]; B.mhist_load = _ml
cur3 = {}; mt3 = B.map_text(MapApi(), "syn", cur3); assert cur3.get("s") == "SYNUSDT" and cur3.get("oi") and cur3.get("crowd") and cur3.get("top") and "r24" in cur3, cur3
B.SDIR = _old_sdir
print("/map: схожі моменти з архіву (розбір дня, кеш, аналоги, фон, помилки): ок")

# час запиту поза вікном біржі (-1021): звірити годинник і повторити один раз; друга така відмова — помилка, без нескінченних повторів
import io as _io5, urllib.error as _ue5
class _R5:
    def __init__(self, b): self.b = b
    def read(self): return self.b
    def __enter__(self): return self
    def __exit__(self, *a): return False
def _mk5(fails):
    st5 = {"n": 0, "urls": []}
    def _open(req, timeout=15):
        u = req.full_url; st5["urls"].append(u)
        if "/fapi/v1/time" in u: return _R5(b'{"serverTime": %d}' % (B.now() + 7000))
        st5["n"] += 1
        if st5["n"] <= fails: raise _ue5.HTTPError(u, 400, "bad", {}, _io5.BytesIO(b'{"code": -1021, "msg": "Timestamp for this request is outside of the recvWindow."}'))
        return _R5(b'{"ok": 1}')
    return st5, _open
_uo5 = B.urllib.request.urlopen
a5 = B.Api("http://x", "k", "s"); st5, B.urllib.request.urlopen = _mk5(1)
assert a5.get("/fapi/v1/openAlgoOrders", symbol="XUSDT") == {"ok": 1} and st5["n"] == 2 and 6000 <= a5.dt <= 8000, (st5, a5.dt)
assert sum("/fapi/v1/time" in u for u in st5["urls"]) == 1 and "timestamp=" in st5["urls"][-1]
a5 = B.Api("http://x", "k", "s"); st5, B.urllib.request.urlopen = _mk5(2)
try:
    a5.post("/fapi/v1/order", symbol="XUSDT"); raise SystemExit("мало впасти")
except B.ApiError as e:
    assert e.code == -1021 and st5["n"] == 2, (e.code, st5["n"])
a5 = B.Api("http://x"); st5, B.urllib.request.urlopen = _mk5(1)
try:
    a5.pub("/fapi/v1/ticker"); raise SystemExit("мало впасти")
except B.ApiError as e:
    assert e.code == -1021 and st5["n"] == 1                                       # непідписаний запит не повторюється
B.urllib.request.urlopen = _uo5
print("час поза вікном біржі (-1021): звірка годинника і один повтор: ок")



# шорт v2 (S1b): правило «останні 30 угод» знято (24.12.2026); зупинка лише за просадкою від піку $3,000; /v2 повертає
f, st, b = mk(); assert B.V2_KILL_DD == 3000
open(B.TRADES, "w").write("".join(json.dumps({"s": "Z", "tags": ["S1b"], "net_usd": -11, "net_pct": -1.1, "mode": B.MODE}) + "\n" for _ in range(40)))
b.autodisable(); assert not st["off"].get("S1b"), st["off"]                                                                      # 40 угод із середнім −1.1%: раніше вимикало, тепер ні
open(B.TRADES, "w").write("".join(json.dumps({"s": "Z", "tags": ["S8"], "net_usd": -11, "net_pct": -1.1, "mode": B.MODE}) + "\n" for _ in range(30)))
b.autodisable(); assert st["off"].get("S8") and not st["off"].get("S1b"), st["off"]                                              # старий сетап S8 — правило лишилось
f, st, b = mk(); rows7 = [600] + [-85] * 34
open(B.TRADES, "w").write("".join(json.dumps({"s": "Z", "tags": ["S1b"], "net_usd": v, "net_pct": v / 10, "mode": B.MODE}) + "\n" for v in rows7))
b.autodisable(); assert not st["off"].get("S1b"), st["off"]                                                                      # пік +600, зараз −2,290: просадка $2,890 — ще не межа
open(B.TRADES, "a").write("".join(json.dumps({"s": "Z", "tags": ["S1b"], "net_usd": -85, "net_pct": -8.5, "mode": B.MODE}) + "\n" for _ in range(2)))
n7 = len(msgs); b.autodisable(); assert st["off"].get("S1b") and "просадка від піку $3060" in msgs[-1] and "/v2" in msgs[-1], msgs[-1]
b.autodisable(); assert len(msgs) == n7 + 1                                                                                       # повідомлення один раз
open(B.TRADES, "a").write(json.dumps({"s": "Z", "tags": ["S1b"], "net_usd": -85, "net_pct": -8.5, "mode": "dry" if B.MODE != "dry" else "live"}) + "\n")
out7 = []; B.command("/v2", st, b, out7.append); assert not st["off"].get("S1b") and "знову ввімкнено" in out7[0] and st["cfg"]["setups"] == ["S1b"], out7
b.autodisable(); assert st["off"].get("S1b")                                                                                      # просадка досі за межею — вимикає знову
f, st, b = mk(); open(B.TRADES, "w").write(""); out7 = []; B.command("/v2", st, b, out7.append); assert "знову ввімкнено" not in out7[0] and out7[0].startswith("✅")
open(B.TRADES, "w").write("")
print("шорт v2: зупинка лише за просадкою $3,000 від піку, /v2 повертає: ок")

# типові суми без змінних середовища (рішення користувача 29.12.2026 «X2» під рахунок ≈ $26k): L1 8 × $1,500, LF 16 × $300, PS 10 × $1,100; зупинки $3,400 / $2,200 / $3,600; денний ліміт збитку ×2
import subprocess as _sp8, sys as _sys8
_env8 = {k: v for k, v in os.environ.items() if not k.startswith(("PS_", "L1_", "LF_", "DAILY_LOSS_X"))}; _env8["BOT_STATE_DIR"] = tempfile.mkdtemp()
_o8 = _sp8.run([_sys8.executable, "-c", "import bot as B; print(B.PSL['usd'], B.PSL['max'], B.PSL['kill_usd'], B.L1['kill_usd'], B.LF['kill_usd'], B.V2_KILL_DD, B.L1['usd'], B.L1['max'], B.LF['usd'], B.LF['max'], B.DAILY_LOSS)"], capture_output=True, text=True, env=_env8, cwd=os.path.dirname(os.path.abspath(__file__)))
assert _o8.stdout.split() == ["1100.0", "10", "3600.0", "3400.0", "2200.0", "3000.0", "1500.0", "8", "300.0", "16", "12.0"], (_o8.stdout, _o8.stderr[-300:])
print("типові суми й зупинки за просадкою з 29.12.2026 (L1 8 × $1,500 / $3,400; LF 16 × $300 / $2,200; PS 10 × $1,100 / $3,600; v2 $3,000; денний ліміт ×2): ок")


# ---- діагностика перезапусків (25.12.2026): позначка «живий», причина завершення, рядок про попередній запуск; /update розрізняє «немає» і «немає звʼязку»
for _p9 in (B.ALIVE, B.EXITF):
    if os.path.exists(_p9): os.remove(_p9)
assert B.prev_exit() == ""                                                                             # даних немає — порожньо, без помилок
B.beat(); _a9 = json.load(open(B.ALIVE)); assert _a9["born"] == B.BORN and abs(_a9["t"] - time.time()) < 5 and set(_a9) == {"born", "t", "rss", "avail"}
json.dump({"born": time.time() - 7200, "t": time.time() - 30, "rss": 210, "avail": 55}, open(B.ALIVE, "w"))    # убито без попередження: позначка є, причини немає
_s9 = B.prev_exit(); assert "працював 2.0 год" in _s9 and "убито без попередження" in _s9 and "210 МБ" in _s9 and "55 МБ" in _s9, _s9
json.dump({"born": time.time() - 3600, "t": time.time() - 5, "rss": 100, "avail": 400}, open(B.ALIVE, "w")); B.note_exit("оновлення коду (команда /update)")
_s9 = B.prev_exit(); assert "причина — оновлення коду (команда /update)" in _s9 and "працював 1.0 год" in _s9 and not os.path.exists(B.EXITF), _s9
open(B.EXITF, "w").write("%d стара причина" % (time.time() - 9000)); json.dump({"born": time.time() - 3600, "t": time.time() - 5, "rss": 1, "avail": 1}, open(B.ALIVE, "w"))
_s9 = B.prev_exit(); assert "стара причина" not in _s9 and "убито без попередження" in _s9, _s9      # причина, записана до старту попереднього процесу, не його
try:
    _up9 = float(open("/proc/uptime").read().split()[0])
except Exception:
    _up9 = None
if _up9 is not None:                                                                                   # остання позначка старша за час роботи сервера — це перезавантаження
    json.dump({"born": time.time() - _up9 - 5000, "t": time.time() - _up9 - 1000, "rss": 1, "avail": 1}, open(B.ALIVE, "w"))
    _s9 = B.prev_exit(); assert "сервер перезавантажився" in _s9, _s9
open(B.ALIVE, "w").write("не json"); assert B.prev_exit() == ""                                        # зіпсований файл — порожньо, без помилок
B.note_exit("помилка URLError: x"); assert "помилка URLError: x" in B.prev_exit() and B.prev_exit() == ""   # причина без позначки; після читання стирається
_real_alive9 = B.ALIVE; B.ALIVE = "/nonexistent-dir-9/alive.json"; B.beat(); B.ALIVE = _real_alive9     # немає куди писати — мовчки, без винятку
f, st, b = mk(); _r9 = json.loads(b.report()["status.json"]); assert isinstance(_r9["mem"], list) and len(_r9["mem"]) == 2 and _r9["up_h"] >= 0
assert "нові входи вимкнено" not in b.status(); st["off"]["S1b"] = True; assert "Шорти v2 (і старі S8): нові входи вимкнено; закрито" in b.status()
import subprocess as _sp9
_real_run9, _real_mt9, _said9 = _sp9.run, os.path.getmtime, []
def _boom9(cmd, **k): raise OSError("немає мережі")
_sp9.run = _boom9; B.MODE = "live"
assert B.git_update(_said9.append) is None and B.git_update(_said9.append, force=True) is None and not _said9      # fetch не вдався: не «оновлень немає» і не перезапуск
f, st, b = mk(); _o9 = []; B.command("/update", st, b, _o9.append); assert len(_o9) == 1 and "Не вдалося" in _o9[0] and "/update" in _o9[0], _o9
import types as _types9
_sp9.run = lambda cmd, **k: _types9.SimpleNamespace(stdout="", returncode=0); os.path.getmtime = lambda p: B.BORN - 100
_o9 = []; B.command("/update", st, b, _o9.append); assert _o9 == ["Оновлень немає."], _o9
_sp9.run = lambda cmd, **k: _types9.SimpleNamespace(stdout="bot/bot.py\n", returncode=0)
if os.path.exists(B.EXITF): os.remove(B.EXITF)
try:
    B.command("/update", st, b, _o9.append); raise AssertionError("мав бути перезапуск")
except SystemExit:
    pass
assert "перезапуск" in _o9[-1] and "оновлення коду (команда /update)" in open(B.EXITF).read()            # причину записано до виходу
os.remove(B.EXITF); _sp9.run, os.path.getmtime = _real_run9, _real_mt9; B.MODE = "dry"
f, st, b = mk(); st["open"].append(dict(s="UPUSDT", tags=["L1"], entry=1.0, usd=100, qty=100, stop=0.66, t_open=0)); f.upnl = lambda: {"UPUSDT": 12.5, "OTHERUSDT": -5.0}
assert json.loads(b.report()["status.json"])["upnl"] == {"UPUSDT": 12.5}                                # нереалізований результат — лише позиції бота
def _bad9(): raise OSError("x")
f.upnl = _bad9; assert json.loads(b.report()["status.json"])["upnl"] is None                           # біржа не відповіла — звіт усе одно складається
f, st, b = mk(); assert json.loads(b.report()["status.json"])["upnl"] == {}
print("діагностика перезапусків, відповіді /update, нереалізований результат у звіті: ок")
