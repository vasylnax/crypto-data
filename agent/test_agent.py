"""Тести агента без мережі й без ключа:  python3 agent/test_agent.py"""
import json, os, sys, tempfile, time
T = tempfile.mkdtemp()
os.environ.update(BOT_STATE_DIR=T, CLAUDE_KEY="test", TG_TOKEN="", TG_CHAT="", COLLECT_DIR=T, AGENT_USD_DAY="8", AGENT_MODELS="claude-fable-5-2,claude-sonnet-5-5",
                  AGENT_TRIAGE_MODEL="claude-haiku-5-5", AGENT_EFFORT="", AGENT_WEB_USES="2", AGENT_MAX_OPEN="8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import agent as A

FA, SO = A.TRADERS
msgs = []; A.tg = lambda m: msgs.append(m); time.sleep = lambda s: None
clock = [int(time.time() * 1000)]; A.now = lambda: clock[0]; now = A.now
MIN = 60_000

# ---- межі: лишились тільки обов'язковий стоп і широкі рамки
n = A.normalize({"action": "short", "stop_pct": 50, "tp_pct": 0.5, "max_hold_min": 99999, "confidence": 0.9, "reason": "x"}, False)
assert n["action"] == "short" and n["stop_pct"] == 25.0 and n["tp_pct"] == 1.0 and n["max_hold_min"] == 10080, n
assert A.normalize({"action": "short", "stop_pct": 5, "tp_pct": 8, "confidence": 0.3, "reason": ""}, False)["action"] == "short"     # порога впевненості більше немає
assert A.normalize({"action": "long", "confidence": 0.9, "reason": ""}, False)["action"] == "skip"                                  # без стопа входу немає
assert A.normalize({"action": "BUY EVERYTHING", "confidence": 1}, False)["action"] == "skip"
assert A.normalize({"action": "short", "confidence": 0.9, "stop_pct": 5, "tp_pct": 5}, True)["action"] == "hold"                     # з позицією лише hold/close
assert A.normalize({"action": "skip", "confidence": "0.3", "recheck_min": 1, "reason": ""}, False)["recheck_min"] == 3
assert A.normalize({"action": "skip", "confidence": 0.3, "recheck_min": 9999}, False)["recheck_min"] == 240
assert A.fmt(0.00001234) == "0.00001234" and A.fmt(67890.12) == "67890" and A.fmt(0.505273) == "0.50527" and A.fmt(123.456) == "123.46" and A.fmt(0) == "0"
assert A.short("claude-fable-5-2") == "Fable 5.2" and A.short("claude-haiku-4-5-20251001") == "Haiku 4.5"

# ---- паперові позиції: вихід за часом/рішенням за ціною відкриття, стоп раніше за тейк, розрив за стоп
T0 = (now() // MIN) * MIN
mk = lambda **k: dict(dict(trader="m", id=1, s="X", side=-1, entry=1.0, t_open=T0, t_last=T0 - 1, stop_pct=6.0, tp_pct=4.0, hold_min=30), **k)
c = lambda rows, t0=T0: [(t0 + i * MIN, o, h, l, cl) for i, (o, h, l, cl) in enumerate(rows)]
r = A.paper_step(mk(), c([(1.0, 1.01, 0.99, 1.0), (1.0, 1.07, 0.95, 1.0)])); assert r["why"] == "стоп" and abs(r["pnl_pct"] - (-6 - 0.3 - 0.25)) < 1e-6, r
r = A.paper_step(mk(), c([(1.0, 1.01, 0.99, 1.0), (1.0, 1.02, 0.955, 0.96)])); assert r["why"] == "тейк" and abs(r["pnl_pct"] - 3.75) < 1e-6, r
r = A.paper_step(mk(), c([(0.98, 1.01, 0.97, 0.98)] * 31)); assert r["why"] == "час" and abs(r["pnl_pct"] - 1.75) < 1e-6 and r["mins"] == 30, r
assert A.paper_step(mk(), c([(1.0, 1.01, 0.99, 0.98)] * 5)) is None
r = A.paper_step(mk(), c([(1.0, 1.01, 0.99, 1.0), (1.10, 1.12, 1.09, 1.1)])); assert r["why"] == "стоп" and abs(r["pnl_pct"] - (-10 - 0.3 - 0.25)) < 1e-6, r     # розрив за стоп
r = A.paper_step(mk(t_close_req=T0 + 90_000), c([(1.0, 1.01, 0.99, 1.0), (1.0, 1.01, 0.99, 0.99), (0.97, 0.98, 0.9, 0.9)])); assert r["why"] == "рішення агента" and abs(r["pnl_pct"] - 2.75) < 1e-6, r
r = A.paper_step(mk(side=1), c([(1.0, 1.05, 0.99, 1.04)])); assert r["why"] == "тейк", r                                              # лонг
r = A.paper_step(mk(side=1), c([(1.0, 1.01, 0.93, 0.95)])); assert r["why"] == "стоп", r
p = mk(); A.paper_step(p, c([(1.0, 1.01, 0.99, 1.0)])); assert p["t_last"] == T0 and A.paper_step(p, c([(1.0, 1.5, 0.5, 1.0)])) is None      # ту саму свічку двічі не рахуємо

# ---- сенсор: різкі рухи, обвали й пампи, ліквідації, стан ринку
SY = ("AAAUSDT", "BBBUSDT", "CCCUSDT", "DDDUSDT", "MOVRUSDT", "BTCUSDT")
A._INFO.update(t=time.time(), d={s: {"status": "TRADING", "onboardDate": now() - 40 * 86400_000} for s in SY})
A._FUND.update(t=time.time(), d={"AAAUSDT": 4})
tk = lambda s, qv, hi, lo, chg: dict(symbol=s, quoteVolume=str(qv), highPrice=str(hi), lowPrice=str(lo), priceChangePercent=str(chg), lastPrice="1")
tick = [tk("AAAUSDT", 9e6, 1.0, 0.55, -35), tk("BBBUSDT", 9e6, 1.55, 1.0, 45), tk("CCCUSDT", 9e9, 1.02, 0.99, 1), tk("DDDUSDT", 2e7, 2.05, 1.95, 2),
        tk("ZZZUSDT", 9e6, 1.0, 0.1, -90), tk("BTCUSDT", 9e9, 101000, 99000, 0.5), tk("MOVRUSDT", 1e6, 1, 0.9, 80)]
px = lambda **kw: [dict(symbol=k + "USDT", price=str(v)) for k, v in kw.items()]
S = A.Sensor(); t0 = now() - 20 * MIN
S.step(px(AAA=0.6, BBB=1.5, CCC=1.0, DDD=2.0, BTC=100000, ZZZ=0.1, MOVR=1.0), tick, liq=[], t=t0); ev = S.drain()
assert sorted((e["s"], e["kind"], e["note"][:5]) for e in ev) == [("AAAUSDT", "mover", "обвал"), ("BBBUSDT", "mover", "памп:")], ev     # ZZZ невідома біржі, MOVR — малий обсяг
S.step(px(AAA=0.6, BBB=1.5, CCC=1.0, DDD=2.0, BTC=100000), None, liq=[], t=t0 + 100_000); assert S.drain() == []                     # повторно не будить
S.step(px(AAA=0.6, BBB=1.5, CCC=1.0, DDD=2.12, BTC=100100), None, liq=[], t=t0 + 200_000); ev = S.drain()
assert len(ev) == 1 and ev[0]["kind"] == "fast" and ev[0]["s"] == "DDDUSDT" and "за 3 хв +6.0%" in ev[0]["note"], ev
assert S.market["n"] == 5 and S.market["up"] == 0 and abs(S.market["btc10"]) < 1e-9, S.market                                        # 10 хв історії ще немає
S.step(px(AAA=0.6, BBB=1.5, CCC=1.0, DDD=2.2, BTC=100100), None, liq=[], t=t0 + 220_000); assert S.drain() == []                     # та сама монета — раз на 30 хв
S.step(px(AAA=0.6, BBB=1.5, CCC=1.0, DDD=2.2, BTC=101000), None, t=t0 + 620_000,
       liq=[("CCCUSDT", "SELL", 200000.0), ("DDDUSDT", "SELL", 120000.0), ("DDDUSDT", "BUY", 40000.0), ("QQQUSDT", "SELL", 9e9)]); ev = S.drain()
assert [(e["s"], e["kind"]) for e in ev] == [("DDDUSDT", "liq")] and "лонгів $120 тис., шортів $40 тис." in ev[0]["note"], ev          # для CCC $200 тис. — дрібниця проти обсягу
assert S.market["up"] == 1 and abs(S.market["btc10"] - 0.01) < 1e-9, S.market
assert A.Sensor.chg(__import__("collections").deque([(0, 1.0), (1_000_000, 2.0)]), 1_000_000, 170_000) == 0.0                         # надто старий знімок — не рух за 3 хв
# монета, що висить у списку пампів/обвалів: без нового руху — раз на 8 год; раніше лише якщо ціна пішла на 12% або памп змінився обвалом
H = 3600_000; mv = lambda S2, t, tick2=None, **kw: (S2.step(px(BTC=100000, CCC=1.0, **kw), tick2 if tick2 is not None else tick, liq=[], t=t), [(e["s"], e["note"][:5]) for e in S2.drain() if e["kind"] == "mover"])[1]
S2 = A.Sensor(); assert sorted(mv(S2, t0, AAA=0.6, BBB=1.5)) == [("AAAUSDT", "обвал"), ("BBBUSDT", "памп:")]
assert mv(S2, t0 + 3 * H, AAA=0.6, BBB=1.5) == [] and mv(S2, t0 + 7 * H, AAA=0.62, BBB=1.45) == []                                     # 2 год минуло, руху немає — мовчить
assert mv(S2, t0 + 7 * H + 60_000, AAA=0.6, BBB=1.25) == [("BBBUSDT", "памп:")]                                                       # -17% від ціни минулого розбору
assert mv(S2, t0 + 8 * H + 120_000, AAA=0.6, BBB=1.25) == [("AAAUSDT", "обвал")]                                                      # 8 год — можна ще раз
tick2 = [tk("BBBUSDT", 9e6, 1.55, 0.9, 5) if x["symbol"] == "BBBUSDT" else x for x in tick]
assert mv(S2, t0 + 10 * H, tick2, AAA=0.6, BBB=1.1) == [("BBBUSDT", "обвал")]                                                         # памп змінився обвалом (-29% від максимуму доби)
S3 = A.Sensor(); S3.seen.update(json.loads(json.dumps(S2.seen)))                                                                      # пам'ять сенсора через файл стану
assert mv(S3, t0 + 10 * H + 300_000, tick2, AAA=0.6, BBB=1.1) == [] and all(isinstance(v, list) for k, v in S3.seen.items() if k[0] == "m")
S3.seen["m:AAAUSDT"] = t0; S3.seen.pop("a:AAAUSDT", None); assert mv(S3, t0 + 4 * H, tick2, AAA=0.6, BBB=1.1) == [] and mv(S3, t0 + 9 * H, tick2, AAA=0.6, BBB=1.1) == [("AAAUSDT", "обвал")]   # запис старого формату
# різкий рух тієї самої монети: повтор лише через FAST_COOL або після нового руху на 12% від ціни минулого розбору
S5 = A.Sensor(); T5 = t0 - 6 * H; base = dict(AAA=0.6, BBB=1.5, CCC=1.0, BTC=100000)
fast_ev = lambda t, d: (S5.step(px(DDD=d, **base), None if t != T5 else tick, liq=[], t=t), [e["s"] for e in S5.drain() if e["kind"] == "fast"])[1]
fast_ev(T5, 2.0); assert fast_ev(T5 + 200_000, 2.12) == ["DDDUSDT"]
fast_ev(T5 + 45 * MIN, 2.12); assert fast_ev(T5 + 45 * MIN + 200_000, 2.25) == []          # 45 хв, нова хвиля +6%, від минулого розбору лише +6% — мовчить
fast_ev(T5 + 50 * MIN, 2.25); assert fast_ev(T5 + 50 * MIN + 200_000, 2.40) == ["DDDUSDT"]  # від минулого розбору +13% — розбирає
fast_ev(T5 + 60 * MIN, 2.40); assert fast_ev(T5 + 60 * MIN + 200_000, 2.26) == []          # 10 хв після розбору, лише −6% — мовчить

# ---- сигнали бота й оголошення біржі
st = A.load_state()
open(A.SIGNALS, "w").write("".join(json.dumps({"t": now() + i, "s": "AAAUSDT", "tags": ["S1b"], "f": -0.08, "oi24": 0.4, "oiusd": 5e6, "taken": True}) + "\n" for i in (5, 6)))
ev = A.ev_signals(st); assert len(ev) == 1 and "S1b" in ev[0]["note"] and "поставив" in ev[0]["note"]; assert A.ev_signals(st) == []       # повтор сигналу — раз на 6 год
# усі сигнали одного скану мають однаковий час — агент бере кожен, а не лише перший; сигнали поза правилами v2 й повтори «уже в роботі» — ні
T9 = now() + 100; mk = lambda s, **kw: json.dumps(dict({"t": T9, "s": s, "tags": ["S1b"], "f": -0.08, "oi24": 0.3, "oiusd": 4e6, "taken": True}, **kw)) + "\n"
open(A.SIGNALS, "a").write(mk("PORTALUSDT", tags=["S8"], taken=None, skip="перерва після угоди") + mk("JOEUSDT") + mk("BMTUSDT", taken=None, skip="уже в роботі") + mk("ALLOUSDT") + mk("BIGUSDT", oiusd=2e7))
ev = A.ev_signals(st); assert sorted(e["s"] for e in ev) == ["ALLOUSDT", "JOEUSDT"], ev
open(A.SIGNALS, "a").write(mk("NILUSDT")); ev = A.ev_signals(st); assert [e["s"] for e in ev] == ["NILUSDT"], ev                   # дописаний у той самий скан пізніше — теж
assert A.ev_signals(st) == []
arts = lambda titles: (lambda url, params, timeout=0: {"data": {"catalogs": [{"articles": [{"id": abs(hash(t)) % 10**8, "title": t, "releaseDate": now()} for t in titles]}]}})
assert A.ev_news(st, arts(["Binance Will Delist OLD"])) == [] and st["news_init"] and st["news_ok"]                                  # перший запуск лише запам'ятовує
ev = A.ev_news(st, arts(["Binance Futures Will Delist USDⓈ-M MOVR Perpetual Contract"]))
assert [e["s"] for e in ev] == ["MOVRUSDT"] and "делістинг" in ev[0]["note"], ev
def boom(*a, **k): raise OSError("403")
assert A.ev_news(st, boom) == [] and st["news_ok"] is False

# ---- ліквідації з файлу записувача
with open(os.path.join(T, "liq-%s.csv" % time.strftime("%Y-%m-%d", time.gmtime())), "w") as f:
    f.write("%d,AAAUSDT,SELL,100,1.0,70000.0\n%d,AAAUSDT,BUY,10,1.0,9000.0\n%d,AAAUSDT,SELL,1,1,5.0\n%d,BBBUSDT,SELL,1,1,1.0\n" % (now() - 2 * MIN, now() - MIN, now() - 90 * MIN, now()))
assert A.liq_sums("AAAUSDT", 10) == (70000.0, 9000.0) and A.liq_sums("AAAUSDT", 120) == (70005.0, 9000.0) and len(A.liq_rows(5)) == 3

# ---- виклик моделі: формат запиту й усі гілки обробки відповіді
calls = []
def fake_api(seq):
    it = iter(seq)
    def f(body, ver=None):
        calls.append((json.loads(json.dumps(body)), ver)); r = next(it)
        if isinstance(r, Exception):
            raise r
        return r
    del calls[:]; return f
use = lambda inp=None, name="decide", **u: {"content": [{"type": "thinking", "thinking": "…", "signature": "sig"}, {"type": "tool_use", "id": "t1", "name": name, "input": inp or {"action": "skip", "confidence": 0.2, "reason": "шум"}}],
                                            "stop_reason": "tool_use", "usage": dict({"input_tokens": 5000, "output_tokens": 800}, **u)}
A.api = fake_api([use(cache_read_input_tokens=3000)])
ans, u, q = A.run("m-ok", "система", "досьє", A.DECIDE, web=True)
b = calls[0][0]
assert ans["action"] == "skip" and u == {"input_tokens": 5000, "output_tokens": 800, "cache_read_input_tokens": 3000, "cache_creation_input_tokens": 0, "web_search_requests": 0} and q == []
assert "tool_choice" not in b and "thinking" not in b and "temperature" not in b and "output_config" not in b and b["max_tokens"] == 16000, b.keys()
assert b["tools"][0]["strict"] is True and b["tools"][0]["input_schema"]["additionalProperties"] is False and b["tools"][0]["name"] == "decide"
assert b["tools"][1] == {"type": "web_search_20250305", "name": "web_search", "max_uses": 2} and b["system"][0]["cache_control"] == {"type": "ephemeral"}
assert b["messages"] == [{"role": "user", "content": "досьє"}] and calls[0][1] == "2026-10-21"
A.api = fake_api([use({"escalate": False, "reason": "буденний рух"}, name="route")]); A.run("m-ok", "с", "д", A.ROUTE, effort="xhigh"); b = calls[0][0]
assert len(b["tools"]) == 1 and b["output_config"] == {"effort": "xhigh"}                                                               # без пошуку, з рівнем зусиль
err = lambda code, msg, ra=None: A.ApiError(code, json.dumps({"type": "error", "error": {"type": "invalid_request_error", "message": msg}}), ra)
A.api = fake_api([err(400, 'tool_choice: type "tool" and "any" are not supported — tools.0.strict: Extra inputs are not permitted'), use()])
A.run("m-strict", "с", "д", A.DECIDE, web=True); assert "strict" not in calls[1][0]["tools"][0] and len(calls[1][0]["tools"]) == 2 and A.OFF["m-strict"] == {"strict"}
A.api = fake_api([use()]); A.run("m-strict", "с", "д", A.DECIDE); assert "strict" not in calls[0][0]["tools"][0]                         # запам'ятовується до перезапуску
A.api = fake_api([err(400, "Web search is not enabled for this organization."), use()])
A.run("m-web", "с", "д", A.DECIDE, web=True); assert len(calls[1][0]["tools"]) == 1 and calls[1][0]["tools"][0]["strict"] is True and A.OFF["m-web"] == {"web"}
A.api = fake_api([err(400, "output_config.effort: Input should be 'low', 'medium' or 'high'"), use()])
A.run("m-eff", "с", "д", A.DECIDE, effort="xhigh"); assert "output_config" not in calls[1][0] and A.OFF["m-eff"] == {"effort"}
A.api = fake_api([err(400, "щось незрозуміле"), err(400, "щось незрозуміле"), use()])                                                   # невідома помилка: вимикаємо можливості по одній
A.run("m-odd", "с", "д", A.DECIDE, web=True, effort="high")
assert len(calls) == 3 and "strict" not in calls[1][0]["tools"][0] and "output_config" in calls[1][0] and len(calls[2][0]["tools"]) == 2 and "output_config" not in calls[2][0] and A.OFF["m-odd"] == {"effort"}
A.api = fake_api([err(400, "щось незрозуміле")] * 4)
try:
    A.run("m-bad", "с", "д", A.DECIDE, web=True, effort="high"); raise SystemExit("мала бути помилка")
except A.ApiError:
    assert len(calls) == 4 and not A.OFF["m-bad"]                                                                                      # нічого не допомогло — нічого й не вимкнено
A.api = fake_api([err(400, "anthropic-version: invalid value"), use()]); A.run("m-ok", "с", "д", A.DECIDE); assert calls[1][1] == "2023-06-01"
A.api = fake_api([err(429, "rate_limit_error", 7.0), err(529, "overloaded"), use()]); assert A.run("m-ok", "с", "д", A.DECIDE)[0]["action"] == "skip" and len(calls) == 3
A.api = fake_api([err(429, "rate_limit_error")] * 3)
try:
    A.run("m-ok", "с", "д", A.DECIDE); raise SystemExit("мала бути помилка")
except A.ApiError as e:
    assert e.code == 429 and len(calls) == 3
for bad in (err(401, "invalid x-api-key"), err(400, "Your credit balance is too low to access the Anthropic API."), err(400, "You have reached your specified API usage limits."),
            A.ApiError(429, '{"error":{"type":"rate_limit_error","details":{"error_code":"enforced_spend_limit_reached"}}}')):
    A.api = fake_api([bad, use()])
    try:
        A.run("m-ok", "с", "д", A.DECIDE); raise SystemExit("мала бути зупинка")
    except A.Halt:
        assert len(calls) == 1
paused = {"content": [{"type": "text", "text": "шукаю"}, {"type": "server_tool_use", "id": "s1", "name": "web_search", "input": {"query": "MOVR delisting"}}],
          "stop_reason": "pause_turn", "usage": {"input_tokens": 6000, "output_tokens": 100, "server_tool_use": {"web_search_requests": 1}}}
A.api = fake_api([paused, use(server_tool_use={"web_search_requests": 1})]); ans, u, q = A.run("m-ok", "с", "д", A.DECIDE, web=True)
assert calls[1][0]["messages"] == [{"role": "user", "content": "д"}, {"role": "assistant", "content": paused["content"]}] and len(calls[1][0]["tools"]) == 2
assert q == ["MOVR delisting"] and u["web_search_requests"] == 2 and u["input_tokens"] == 11000
A.api = fake_api([{"content": [{"type": "thinking", "thinking": "…", "signature": "s"}], "stop_reason": "max_tokens", "usage": {"output_tokens": 16000}}, use()])
A.run("m-ok", "с", "д", A.DECIDE); assert calls[1][0]["max_tokens"] == 32000 and len(calls[1][0]["messages"]) == 1
text = {"content": [{"type": "text", "text": "Думаю, що це шум."}], "stop_reason": "end_turn", "usage": {"input_tokens": 1, "output_tokens": 1}}
A.api = fake_api([text, use()]); A.run("m-ok", "с", "д", A.DECIDE)
assert calls[1][0]["messages"][1] == {"role": "assistant", "content": text["content"]} and "decide" in calls[1][0]["messages"][2]["content"]
A.api = fake_api([text, text])
try:
    A.run("m-ok", "с", "д", A.DECIDE); raise SystemExit("мала бути помилка")
except RuntimeError as e:
    assert "не повернула" in str(e)
A.api = fake_api([{"content": [{"type": "text", "text": 'Рішення: {"action": "skip", "confidence": 0.1, "reason": "нічого"} — усе.'}], "stop_reason": "end_turn", "usage": {}}])
assert A.run("m-ok", "с", "д", A.DECIDE)[0] == {"action": "skip", "confidence": 0.1, "reason": "нічого"}
assert abs(A.usd(FA, {"input_tokens": 10000, "output_tokens": 2000, "cache_read_input_tokens": 3000, "web_search_requests": 2}) - 0.1806) < 1e-9
assert abs(A.usd("claude-haiku-5-5", {"input_tokens": 6000, "output_tokens": 600}) - 0.0009) < 1e-9

# ---- повний прохід: сенсор → сортування → два трейдери → вхід на відкритті наступної хвилини → закриття з фандингом
kl = lambda n, step, px=1.0: [[now() - (n - i) * step, str(px), str(px * 1.01), str(px * 0.99), str(px), "1000", now() - (n - i) * step + step - 1, "50000", 100, "600", "30000", "0"] for i in range(n)]
script = {"candles": [], "funding": []}
def fake_pub(path, **p):
    if path == "/fapi/v1/klines":
        if "startTime" in p:
            return [[t, str(o), str(h), str(l), str(cl), "1", t + MIN - 1, "1000", 1, "1", "500", "0"] for t, o, h, l, cl in script["candles"] if t >= p["startTime"]]
        return kl(p.get("limit", 10), {"1m": MIN, "5m": 5 * MIN, "1h": 60 * MIN, "1d": 1440 * MIN}[p["interval"]])
    if path == "/fapi/v1/ticker/24hr": return dict(lastPrice="1.0", highPrice="1.4", lowPrice="0.9", quoteVolume="2e7", priceChangePercent="-20")
    if path == "/fapi/v1/ticker/price": return {"symbol": p["symbol"], "price": "1.01"}
    if path.startswith("/futures/data/"): return [{"sumOpenInterestValue": "5e6", "CMCCirculatingSupply": "2e7", "longShortRatio": "1.5", "buySellRatio": "0.9"}] * p["limit"]
    if path == "/fapi/v1/premiumIndex": return {"lastFundingRate": "-0.0008", "nextFundingTime": now() + 10 * MIN, "markPrice": "1.0", "indexPrice": "1.002"}
    if path == "/fapi/v1/fundingRate": return script["funding"] if "startTime" in p else [{"fundingRate": "-0.0005", "fundingTime": 1}] * 6
    if path == "/fapi/v1/depth": return {"bids": [["0.999", "1000"], ["0.97", "5000"]], "asks": [["1.001", "800"], ["1.04", "9000"]]}
    raise AssertionError(path)
A.pub = fake_pub
def fake_http(url, params=None, **k):
    if "hyperliquid" in url:
        assert k["body"] == {"type": "metaAndAssetCtxs"}
        return [{"universe": [{"name": "BTC"}, {"name": "AAA"}, {"name": "kPEPE"}]}, [{"markPx": "100000", "funding": "0.0000125", "openInterest": "10", "dayNtlVlm": "1e9"},
                {"markPx": "0.99", "funding": "-0.0003", "openInterest": "2000000", "dayNtlVlm": "4e6"}, {"markPx": "0.012", "funding": "0.00001", "openInterest": "1e9", "dayNtlVlm": "5e7"}]]
    assert "bybit" in url and params == {"category": "linear", "symbol": "AAAUSDT"}, (url, params)
    return {"retCode": 0, "result": {"list": [{"symbol": "AAAUSDT", "lastPrice": "1.005", "openInterestValue": "3000000", "fundingRate": "-0.0004", "turnover24h": "8000000", "fundingIntervalHour": "4"}]}}
A.http_json = fake_http
assert A.hyper("1000PEPEUSDT", 0.0125).startswith("HYPERLIQUID: ціна 0.012 (-4.00% до Binance), OI $12.0 млн") and A.hyper("NOPEUSDT", 1.0) is None and A.bybit("AAAUSDT", 1.0).startswith("BYBIT: ціна 1.005")
seen = {"route": {"escalate": True, "reason": "OI росте на обвалі"}, "dec": {}, "n": []}
def fake_run(model, system, user_text, tool, web=False, effort=None, max_tokens=16000):
    seen["n"].append((model, tool["name"])); seen[model] = user_text; seen["sys:" + model] = system
    if tool["name"] == "route":
        return dict(seen["route"]), {"input_tokens": 6000, "output_tokens": 600}, []
    d = seen["dec"][model]
    if isinstance(d, Exception):
        raise d
    return dict(d), {"input_tokens": 9000, "output_tokens": 1500, "server_tool_use": None, "web_search_requests": 1}, ["AAA token news"]
A.run = fake_run
journal_types = lambda: [r["type"] for r in A.rows()]
st = A.load_state(); st["news"] = [{"t": 0, "title": "Binance Will Delist AAA", "cat": "делістинг"}]; st["market"] = {"t": now(), "btc10": -0.012, "up": 3, "dn": 41, "n": 230}
SHORT = {"action": "short", "stop_pct": 6, "tp_pct": 8, "max_hold_min": 45, "confidence": 0.4, "reason": "натовп заходить у лонг, OI росте"}
seen["dec"] = {FA: SHORT, SO: {"action": "skip", "confidence": 0.3, "recheck_min": 10, "reason": "рано"}}
A.enqueue(st, [{"kind": "mover", "s": "AAAUSDT", "note": "обвал: -40% від максимуму доби", "t": now()}, {"kind": "fast", "s": "AAAUSDT", "note": "різкий рух: за 3 хв -5%", "t": now()}])
assert len(st["queue"]) == 1 and st["queue"][0]["kind"] == "fast" and "також різкий рух" in st["queue"][0]["note"]                    # дві події по монеті злились в одну
assert A.cycle(st, "ПАМ'ЯТКА") and seen["n"] == [("claude-haiku-5-5", "route")] and st["queue"][0].get("ok") and not st["pos"]         # прохід 1: сортування
for part in ("ПОДІЯ: обвал", "РИНОК: BTC за 10 хв -1.20%", "впали на 4% і більше: 41", "НАТОВП", "ТОП-ТРЕЙДЕРИ", "КАПІТАЛІЗАЦІЯ в обігу ≈ $20.0 млн", "OI на Binance = 25%", "інтервал 4 год",
             "до індексу спот-ціни -0.20%", "ЛІКВІДАЦІЇ на Binance за 10 хв: лонгів $70 тис., шортів $9 тис.", "Binance Will Delist AAA", "СВІЧКИ 5 хв", "+10"):
    assert part in seen["claude-haiku-5-5"], part
assert "СВІЧКИ 1 хв" not in seen["claude-haiku-5-5"] and "ПАМ'ЯТКА" in seen["sys:claude-haiku-5-5"]
assert A.cycle(st, "ПАМ'ЯТКА") and sorted(seen["n"][1:]) == [(FA, "decide"), (SO, "decide")]                                           # прохід 2: обидва трейдери
assert seen[FA].endswith("викликом інструмента decide.") and seen["claude-haiku-5-5"].endswith("викликом інструмента route.")
for part in ("ПОДІЯ: обвал", "ТЕЙКЕРИ", "СТАКАН, $ тис. (продаж / купівля): у межах 1%: 1 / 1", "BYBIT: ціна 1.005 (+0.50% до Binance), OI $3.0 млн", "HYPERLIQUID: ціна 0.99 (-1.00% до Binance), OI $2.0 млн, фандинг -0.0300% за годину", "BTC: за годину",
             "СВІЧКИ 1 день", "СВІЧКИ 1 год", "СВІЧКИ 1 хв", "ТВОЯ СТАТИСТИКА: закритих угод ще немає", "Усього твоїх паперових позицій: 0 з 8"):
    assert part in seen[FA], part
assert seen["sys:" + FA].startswith("Ти керуєш паперовим рахунком") and seen["sys:" + FA].endswith("ПАМ'ЯТКА")
assert len(st["pos"]) == 1 and st["pos"][0]["trader"] == FA and st["pos"][0]["entry"] is None and st["pos"][0]["px_dec"] == 1.01
assert "Fable 5.2 (папір): ШОРТ AAAUSDT ≈ 1.01" in msgs[-1] and "Шукав: AAA token news" in msgs[-1], msgs[-1]
assert st["wake"] and st["wake"][0]["trader"] == SO and st["wake"][0]["n"] == 1 and journal_types() == ["triage", "decision", "decision"]
assert abs(A.spent(st) - (0.0009 + (9000 * 8 + 1500 * 40) / 1e6 + 0.01 + (9000 * 2 + 1500 * 10) / 1e6 + 0.01)) < 1e-3, A.spent(st)
t_dec = now(); M1 = (t_dec // MIN + 1) * MIN
A.paper_tick(st); assert st["pos"][0]["entry"] is None                                                                               # наступна хвилина ще не настала
script["candles"] = [(M1 - MIN, 0.5, 0.5, 0.5, 0.5), (M1, 1.02, 1.03, 1.00, 1.01), (M1 + MIN, 1.01, 1.02, 0.93, 0.94), (M1 + 2 * MIN, 0.94, 0.95, 0.9, 0.9)]
script["funding"] = [{"fundingTime": M1 - 5, "fundingRate": "-0.05"}, {"fundingTime": M1 + MIN + 2, "fundingRate": "-0.001"}, {"fundingTime": M1 + 3 * MIN, "fundingRate": "-0.05"}]
clock[0] = M1 + MIN - 1; A.paper_tick(st); assert st["pos"][0]["entry"] is None                                                       # свічка входу ще не закрилась
clock[0] = M1 + MIN + 5; A.paper_tick(st); p = st["pos"][0]
assert p["entry"] == 1.02 and p["t_open"] == M1 and p["t_last"] == M1, p                                                              # вхід за ціною відкриття наступної хвилини, а не за ціною з досьє
clock[0] = M1 + 3 * MIN; A.paper_tick(st); assert not st["pos"]
cl = [r for r in A.rows() if r["type"] == "close"][-1]; op = [r for r in A.rows() if r["type"] == "open"][-1]
assert cl["why"] == "тейк" and cl["fund_pct"] == -0.1 and abs(cl["pnl_pct"] - (8 - 0.25 - 0.1)) < 1e-6 and cl["trader"] == FA and cl["kind"] == "fast", cl   # шорт платить від'ємний фандинг
assert op["entry"] == 1.02 and op["px_seen"] == 1.0 and op["px_dec"] == 1.01 and op["lag_s"] >= 0 and "закрито +7.65% (тейк" in msgs[-1], (op, msgs[-1])
# повторна перевірка стосується лише того трейдера, який її просив
clock[0] += 11 * MIN; del seen["n"][:]; seen["dec"][SO] = dict(SHORT, action="long")
A.enqueue(st, A.ev_wake(st)); assert st["queue"][0]["kind"] == "recheck" and st["queue"][0]["trader"] == SO
assert A.cycle(st, "") and seen["n"] == [(SO, "decide")] and len(st["pos"]) == 1 and st["pos"][0]["side"] == 1 and st["pos"][0]["trader"] == SO
assert "ТВОЇ МИНУЛІ РІШЕННЯ по цій монеті" in seen[SO] and "skip (впевн. 0.30)" in seen[SO]
# сенсорна подія по монеті, яку щойно дивились, сортування не проходить; новина йде напряму обом, але в Sonnet уже є позиція
del seen["n"][:]; A.enqueue(st, [{"kind": "mover", "s": "AAAUSDT", "note": "ще раз", "t": now()}]); assert not A.cycle(st, "") and not seen["n"] and not st["queue"]
seen["dec"][FA] = {"action": "skip", "confidence": 0.2, "reason": "делістинг уже в ціні"}
A.enqueue(st, [{"kind": "news", "s": "AAAUSDT", "note": "оголошення Binance (делістинг): …", "t": now()}]); assert A.cycle(st, "") and seen["n"] == [(FA, "decide")]
# вхід Sonnet, перевірка позиції після нової події, закриття за рішенням — теж за ціною відкриття наступної хвилини
M2 = (now() // MIN + 1) * MIN; script["candles"] = [(M2 + i * MIN, 2.0, 2.02, 1.98, 2.0) for i in range(12)] + [(M2 + 12 * MIN, 2.1, 2.2, 1.0, 1.5)]; script["funding"] = []
clock[0] = M2 + 11 * MIN; A.paper_tick(st); p = st["pos"][0]; assert p["entry"] == 2.0 and p["t_last"] == M2 + 10 * MIN; clock[0] += 1000
assert "ТВОЯ ВІДКРИТА ПОЗИЦІЯ" not in seen[SO]
ev = A.position_events(st, [{"kind": "liq", "s": "AAAUSDT", "note": "сплеск ліквідацій", "t": now()}]); assert len(ev) == 1 and ev[0]["trader"] == SO and A.position_events(st, ev) == []
del seen["n"][:]; seen["dec"][SO] = {"action": "hold", "confidence": 0.6, "stop_pct": 3, "reason": "підтягую стоп"}
A.enqueue(st, ev); A.cycle(st, ""); assert seen["n"] == [(SO, "decide")] and p["stop_pct"] == 3.0 and "ТВОЯ ВІДКРИТА ПОЗИЦІЯ по цій монеті: лонг з 2" in seen[SO]
p["t_check"] = 0; seen["dec"][SO] = {"action": "close", "confidence": 0.6, "reason": "сценарій скасовано"}
A.enqueue(st, A.position_events(st, [{"kind": "fast", "s": "AAAUSDT", "note": "різкий рух", "t": now()}])); A.cycle(st, ""); assert p.get("t_close_req") == now() and st["pos"]
clock[0] = M2 + 13 * MIN + 1; A.paper_tick(st); cl = [r for r in A.rows() if r["type"] == "close"][-1]
assert not st["pos"] and cl["why"] == "рішення агента" and abs(cl["pnl_pct"] - (5 - 0.25)) < 1e-6 and cl["trader"] == SO and "fund_pct" in cl, cl      # закрито по 2.1, обвал цієї ж свічки вже не зачепив
assert A.total_pnl(SO) == (1, 4.75) and A.total_pnl(FA)[0] == 1
# одразу після закриття повторний вхід у ту саму монету не відкривається; сигнал бота, який обидва пропустили, іде в Telegram
seen["dec"] = {FA: {"action": "skip", "confidence": 0.3, "reason": "OI монети завеликий"}, SO: dict(SHORT)}; st["seen"].pop("x:AAAUSDT", None)
A.enqueue(st, [{"kind": "signal", "s": "AAAUSDT", "note": "сигнал бота S1b", "t": now()}]); A.cycle(st, ""); k = len(msgs); A.cycle(st, "")
assert not st["pos"] and len(msgs) == k + 2 and all("пропустив би AAAUSDT" in m for m in msgs[-2:]) and "[10 хв після попередньої угоди" in msgs[-1]
# збій одного трейдера не заважає іншому; п'ять збоїв поспіль — трейдера вимкнено на годину
seen["dec"] = {FA: RuntimeError("API 529: overloaded"), SO: dict(SHORT)}; clock[0] += 20 * MIN
for i in range(5):
    A.consult(st, {"kind": "news", "s": "BBBUSDT", "note": "оголошення", "t": now()}, "")
assert [p["trader"] for p in st["pos"]] == [SO] and st["off_until"][FA] > now() and "п'ять разів поспіль" in msgs[-1] and A.live_traders(st) == [SO]
# зупинка (ключ, оплата): рішення справного трейдера застосовується, далі виняток іде в головний цикл
st["off_until"] = {}; st["pos"] = []; seen["dec"] = {FA: A.Halt("оплата"), SO: dict(SHORT)}
try:
    A.consult(st, {"kind": "news", "s": "CCCUSDT", "note": "оголошення", "t": now()}, ""); raise SystemExit("мала бути зупинка")
except A.Halt:
    assert [p["s"] for p in st["pos"]] == ["CCCUSDT"]
# AGENT_ONLY: дорогу модель кличуть лише на вказані види подій; свою позицію вона веде сама незалежно від виду
st["pos"] = []; st["off_until"] = {}; seen["dec"] = {FA: dict(SHORT), SO: dict(SHORT)}; A.ONLY = {FA: {"news"}}; clock[0] += 20 * MIN
A.consult(st, {"kind": "mover", "s": "DDDUSDT", "note": "памп: за 24 год +40%", "t": now()}, ""); assert [p["trader"] for p in st["pos"]] == [SO]
A.consult(st, {"kind": "news", "s": "EEEUSDT", "note": "оголошення Binance (делістинг)", "t": now()}, ""); assert sorted((p["s"], p["trader"]) for p in st["pos"]) == sorted([("DDDUSDT", SO), ("EEEUSDT", FA), ("EEEUSDT", SO)])
k = len(A.rows()); A.consult(st, {"kind": "position", "s": "EEEUSDT", "note": "перевірка позиції", "t": now()}, "")   # свою позицію дорога модель веде, хоч вид події не «news»
assert sorted(r["trader"] for r in A.rows()[k:] if r["type"] == "decision") == sorted([FA, SO])
A.ONLY = {}; st["pos"] = []
# денна межа витрат і розтягування бюджету на добу
seen["dec"] = {FA: dict(SHORT), SO: dict(SHORT)}; st["pos"] = []; del seen["n"][:]
day = time.strftime("%Y-%m-%d", time.gmtime()); real_time = time.time
st["spend"] = {day: 7.99}; assert A.allow(st, "news") and A.allow(st, "position"); st["spend"] = {day: 8.0}; assert not A.allow(st, "news") and not A.allow(st, "fast")
A.enqueue(st, [{"kind": "news", "s": "DDDUSDT", "note": "оголошення", "t": now()}, {"kind": "fast", "s": "DDDUSDT", "note": "рух", "t": now()}]); A.cycle(st, ""); A.cycle(st, "")
assert not seen["n"] and not st["pos"] and not st["queue"]                                                                           # бюджет вичерпано — моделей не викликаємо
time.time = lambda: 86400 * 20000 + 3600.0; d2 = time.strftime("%Y-%m-%d", time.gmtime())                                            # 01:00 UTC: подіям сенсора доступно 7/24 бюджету
st["spend"] = {d2: 2.0}; assert A.allow(st, "fast") and A.allow(st, "mover"); st["spend"] = {d2: 2.5}; assert not A.allow(st, "fast") and A.allow(st, "signal") and A.allow(st, "recheck")
time.time = real_time
# порядок у черзі, старіння подій, статистика за годину, придатність стану до запису
st["queue"] = []; A.enqueue(st, [{"kind": "mover", "s": "A1USDT", "note": "a", "t": now()}, {"kind": "fast", "s": "A2USDT", "note": "b", "t": now() - 5 * MIN},
                                 {"kind": "fast", "s": "A3USDT", "note": "c", "t": now()}, {"kind": "signal", "s": "A4USDT", "note": "d", "t": now()},
                                 {"kind": "position", "s": "A5USDT", "trader": FA, "note": "e", "t": now()}, {"kind": "liq", "s": "A6USDT", "note": "f", "t": now() - 13 * MIN},
                                 {"kind": "signal", "s": "A7USDT", "note": "g", "t": now() - 40 * MIN}])
assert [e["s"][:2] for e in st["queue"]] == ["A5", "A7", "A4", "A3", "A2", "A1"], [e["s"] for e in st["queue"]]                        # A6 застаріла; свіжі події сенсора — першими
st["queue"] = []; st["stat_h"] = "2020-01-01 00"; st["stat"] = {"triaged": 3}; A.hourly(st)
assert A.rows()[-1]["type"] == "stats" and A.rows()[-1]["triaged"] == 3 and st["stat"] == {} and st["stat_h"] != "2020-01-01 00"
assert set(journal_types()) == {"triage", "decision", "open", "close", "stats"} and all("t" in r for r in A.rows())
A.save_state(st); st2 = A.load_state(); assert st2["spend"] == st["spend"] and json.loads(json.dumps(st2))
assert "EVAA" not in open(A.PLAYBOOK).read() and "EVAA" not in A.SYSTEM and "tool_choice\": {" not in open(A.__file__).read()
# види подій: типово лише сигнали бота й оголошення; різкий рух по монеті з відкритою позицією все одно будить перевірку позиції
assert A.KINDS == {"signal", "news"}
st_k = {"pos": [{"s": "QQQUSDT", "trader": SO, "entry": 1.0, "t_open": now(), "hold_min": 600}], "queue": [], "wake": []}
got = A.intake(st_k, [{"kind": "fast", "s": "QQQUSDT", "note": "різкий рух", "t": now()}, {"kind": "mover", "s": "RRRUSDT", "note": "памп", "t": now()},
                      {"kind": "signal", "s": "SSSUSDT", "note": "сигнал", "t": now()}, {"kind": "news", "s": "TTTUSDT", "note": "делістинг", "t": now()}])
assert sorted((e["kind"], e["s"]) for e in got) == [("news", "TTTUSDT"), ("position", "QQQUSDT"), ("signal", "SSSUSDT")], got
# Hyperliquid: знімок раз на годину, список гаманців — із гілки hl-wallets, власний відбір лише коли списку немає понад 3 доби
import types
calls = {"wallets": 0, "snap": 0}; put_log = []
def fake_snap(out, W, t=None):
    calls["snap"] += 1; d = os.path.join(out, "snap", "2026-12-10"); os.makedirs(d, exist_ok=True); pth = os.path.join(d, "07.json.gz")
    open(pth, "wb").write(b"x"); return pth, [{"a": w["a"], "pos": []} for w in W], {}
HLM = types.SimpleNamespace(wallets=lambda: calls.__setitem__("wallets", calls["wallets"] + 1) or [{"a": "0xown"}], snap=fake_snap)
fresh = lambda u: json.dumps({"t": time.time() - 3600, "wallets": [{"a": "0x1"}, {"a": "0x2"}]}).encode()
hs = {}; r = A.hl_once(hs, fetch=fresh, put=lambda n, raw: put_log.append(n), mod=HLM)
assert r[1] == 2 and put_log == ["hl/2026-12-10/07.json.gz"] and calls == {"wallets": 0, "snap": 1}, (r, put_log, calls)
def down(u):
    raise OSError("нема мережі")
hs2 = {}; r = A.hl_once(hs2, fetch=down, put=lambda n, raw: None, mod=HLM); assert r[1] == 1 and calls["wallets"] == 1      # списку немає — власний відбір
r = A.hl_once(hs2, fetch=down, put=lambda n, raw: None, mod=HLM); assert calls["wallets"] == 1                                  # але не частіше ніж раз на 12 год
stale = lambda u: json.dumps({"t": time.time() - 5 * 86400, "wallets": [{"a": "0x9"}]}).encode()
hs3 = {"hl_own_t": time.time()}; assert A.hl_once(hs3, fetch=stale, put=lambda n, raw: None, mod=HLM) is None                 # старий список не беремо, свіжого відбору ще не можна
def bad_put(n, raw):
    raise OSError("409")
r = A.hl_once(hs, fetch=fresh, put=bad_put, mod=HLM); assert r is not None                                                       # не вдалось викласти — знімок лишається, агент живе
# ---- тінь: живі позиції бота → рішення лише в журнал (12.12.2026)
H = 3600_000; A.shadow_prices = lambda: {"LIVEUSDT": 1.0, "NEWUSDT": 1.0}
bot = {"open": [{"s": "LIVEUSDT", "side": "L", "tags": ["L1"], "entry": 0.8, "stop": 0.528, "tp": 1.6, "usd": 750.0, "t_open": now() - 3 * H, "hold_h": 720.0},
                {"s": "NEWUSDT", "tags": ["S1b"], "entry": 1.0, "stop": 1.08, "tp": 0.88, "usd": 1000.0, "t_open": now() - H}]}
json.dump(bot, open(A.BOT_STATE, "w"))
st = A.load_state(); st["queue"] = []; st["spend"] = {}; st["market"] = {"t": now(), "btc10": 0.0, "up": 10, "dn": 10, "n": 230}
ev = A.shadow_events(st); assert len(ev) == 1 and ev[0]["kind"] == "shadow" and ev[0]["s"] == "LIVEUSDT" and "перша перевірка" in ev[0]["note"], ev      # NEWUSDT молодша за 2 год
assert A.shadow_events(st) == []                                                                                                    # щойно пробували — не частіше ніж раз на 30 хв
seen["dec"][A.SHADOW_MODEL] = {"action": "move_stop", "stop_px": 0.7, "confidence": 0.7, "reason": "OI пішов з монети"}; m0 = len(msgs); sp0 = A.spent(st)
A.shadow_consult(st, ev[0], "")
r = A.rows()[-1]; assert r["type"] == "shadow" and r["action"] == "move_stop" and r["stop_px"] == 0.7 and r["rule"] == "L1" and r["side"] == 1 and r["pnl_pct"] > 0 and r["n"] == 1 and r["entry"] == 0.8, r
assert "ЖИВА ПОЗИЦІЯ БОТА" in seen[A.SHADOW_MODEL] and seen["sys:" + A.SHADOW_MODEL].startswith("Ти дивишся на ЖИВУ позицію") and seen["n"][-1] == (A.SHADOW_MODEL, "manage")
assert len(msgs) == m0 + 1 and "Тінь" in msgs[-1] and "бот нічого не міняє" in msgs[-1] and A.spent(st) > sp0 and not st["pos"]              # лише запис: паперових позицій не з'явилось
assert A.shadow_events(st) == []                                                                                                    # наступна перевірка не раніше ніж за 2 год
clock[0] += 3 * H; ev = A.shadow_events(st); assert len(ev) == 1 and ev[0]["s"] == "NEWUSDT" and "S1b" in ev[0]["note"], ev                 # тепер черга другої позиції
seen["dec"][A.SHADOW_MODEL] = {"action": "hold", "confidence": 0.4, "reason": "нічого нового"}; m0 = len(msgs); A.enqueue(st, ev); assert A.cycle(st, "")
r = A.rows()[-1]; assert r["type"] == "shadow" and r["action"] == "hold" and r["side"] == -1 and len(msgs) == m0 and not st["queue"], r     # через чергу; «тримати» — без повідомлення
assert A.shadow_events(st) == []                                                                                                    # LIVE: 3 год після перевірки, ціна та сама, до планової далеко
A.shadow_prices = lambda: {"LIVEUSDT": 1.25, "NEWUSDT": 1.0}; ev = A.shadow_events(st); assert len(ev) == 1 and ev[0]["s"] == "LIVEUSDT" and "ціна змінилась на +" in ev[0]["note"], ev
A.shadow_consult(st, ev[0], ""); assert "Твоє попереднє рішення" in seen[A.SHADOW_MODEL] and A.rows()[-1]["n"] == 2
clock[0] += 25 * H; A.shadow_prices = lambda: {}; ev = A.shadow_events(st); assert len(ev) == 1 and "планова перевірка" in ev[0]["note"], ev
day = time.strftime("%Y-%m-%d", time.gmtime()); st["shadow"][ev[0]["key"]]["t_try"] = 0; st["shadow_day"] = {day: A.SHADOW_DAY}; assert A.shadow_events(st) == []   # денна межа
st["shadow_day"] = {day: 0}; st["spend"] = {day: A.BUDGET * 0.85}; assert A.shadow_events(st) == []; st["spend"] = {}                # останні 20% бюджету — не для тіні
assert A.shadow_norm({"action": "move_stop"}, 1)["action"] == "hold" and A.shadow_norm({"action": "add", "add_pct": 500, "confidence": 2}, 1) == {"action": "add", "stop_px": None, "add_pct": 100, "confidence": 1, "reason": ""}
assert A.shadow_norm({"action": "sell all"}, -1)["action"] == "hold"
json.dump({"open": []}, open(A.BOT_STATE, "w")); assert A.shadow_events(st) == [] and st["shadow"] == {}                             # позиції закрились — пам'ять чиститься
os.remove(A.BOT_STATE); assert A.shadow_events(st) == []                                                                            # файла бота немає — тихо нічого
print("агент: тінь по живих позиціях бота: ок")
print("агент: усі тести пройдено (%d записів у журналі, %d повідомлень)" % (len(A.rows()), len(msgs)))

# ---- разове завантаження OI з Bybit: сторінки, монета без Bybit, продовження з місця зупинки
import tempfile as _tf, gzip as _gz
_d = _tf.mkdtemp(); A.SDIR = _d; A.BYBIT_OI_LIST = os.path.join(_d, "list.json")
json.dump({"id": "t1", "start": 0, "end": 450 * 3600_000, "symbols": ["AAAUSDT", "ZZZUSDT"]}, open(A.BYBIT_OI_LIST, "w"))
calls = []
def _fetch(url, p):
    calls.append(url)
    if url.endswith("/tickers"): return {"result": {"list": [{"symbol": "AAAUSDT", "lastPrice": "1.0"}]}}
    if url.endswith("/ticker/price"): return {"price": "1.01"}
    hs = [h for h in range(450, 0, -1) if h * 3600_000 <= p["endTime"]][:p["limit"]]
    return {"result": {"list": [{"timestamp": str(h * 3600_000), "openInterest": str(1000 + h)} for h in hs]}}
puts = {}
assert A.bybit_oi_job(fetch=_fetch, put=lambda n, raw: puts.__setitem__(n, raw), pause=0) == 2
r = json.loads(_gz.decompress(puts["bybit_oi/AAAUSDT.json.gz"])); assert len(r["oi"]) == 450 and r["oi"][0][0] < r["oi"][-1][0] and r["binance_px"] == 1.01, (len(r["oi"]), r.get("binance_px"))
assert json.loads(_gz.decompress(puts["bybit_oi/ZZZUSDT.json.gz"]))["oi"] == [] and "bybit_oi/_done.json" in puts
n0 = len(calls); assert A.bybit_oi_job(fetch=_fetch, put=lambda n, raw: puts.__setitem__(n, raw), pause=0) == 0 and len(calls) == n0 + 1   # повторно нічого не качає
print("агент: завантаження OI з Bybit: ок")

# ---- разове завантаження монет, які є лише на Bybit: відбір (немає на Binance, не стейбл), сторінки, продовження
A.BYBIT_ONLY = os.path.join(_d, "only.json"); json.dump({"id": "o1", "start": 0, "end": 2500 * 3600_000, "max": 5}, open(A.BYBIT_ONLY, "w")); calls2 = []
def _f2(url, p):
    calls2.append(url)
    if url.endswith("/instruments-info"):
        mk = lambda b, **kw: dict(dict(symbol=b + "USDT", baseCoin=b, quoteCoin="USDT", contractType="LinearPerpetual", status="Trading", launchTime="0"), **kw)
        return {"result": {"list": [mk("ONLY"), mk("1000PEPE"), mk("USDC"), mk("OLD", status="Closed"), mk("LATE", launchTime=str(2400 * 3600_000))], "nextPageCursor": ""}}
    if url.endswith("/exchangeInfo"): return {"symbols": [{"baseAsset": "1000PEPE", "quoteAsset": "USDT"}, {"baseAsset": "BTC", "quoteAsset": "USDT"}]}
    if url.endswith("/tickers"): return {"result": {"list": [{"symbol": "ONLYUSDT", "turnover24h": "5"}, {"symbol": "LATEUSDT", "turnover24h": "9"}]}}
    a, b = (p.get("start", p.get("startTime")), p.get("end", p.get("endTime"))); hs = [h for h in range(2500, 0, -1) if a <= h * 3600_000 <= b][:p["limit"]]
    if url.endswith("/kline"): return {"result": {"list": [[str(h * 3600_000), "1", "1.2", "0.9", "1.1", "10", "11"] for h in hs]}}
    if url.endswith("/open-interest"): return {"result": {"list": [{"timestamp": str(h * 3600_000), "openInterest": str(100 + h)} for h in hs]}}
    if url.endswith("/funding/history"): return {"result": {"list": [{"fundingRateTimestamp": str(h * 3600_000), "fundingRate": "0.0001"} for h in hs if h % 8 == 0]}}
    return {"result": {"list": [{"timestamp": str(h * 3600_000), "buyRatio": "0.6", "sellRatio": "0.4"} for h in hs]}}
puts2 = {}
assert A.bybit_only_job(fetch=_f2, put=lambda n, raw: puts2.__setitem__(n, raw), pause=0) == 2, list(puts2)
assert set(puts2) == {"bybit_only/ONLYUSDT.json.gz", "bybit_only/LATEUSDT.json.gz", "bybit_only/_done.json"}, list(puts2)       # PEPE є на Binance, USDC — стейбл, OLD не торгується
r = json.loads(_gz.decompress(puts2["bybit_only/ONLYUSDT.json.gz"])); assert len(r["t"]) == 2500 and r["t"][0] == 1 and r["t"][-1] == 2500 and len(r["oi"]) == 2500 and len(r["ls"]) == 2500 and len(r["fr"]) == 312 and r["c"][0] == 1.1, (len(r["t"]), len(r["oi"]), len(r["fr"]))
r2 = json.loads(_gz.decompress(puts2["bybit_only/LATEUSDT.json.gz"])); assert r2["t"][0] == 2400 and len(r2["t"]) == 101, (r2["t"][:2], len(r2["t"]))     # історія з дати лістингу
n0 = len(calls2); assert A.bybit_only_job(fetch=_f2, put=lambda n, raw: puts2.__setitem__(n, raw), pause=0) == 0 and len(calls2) == n0                 # завершене завдання більше нічого не питає
print("агент: завантаження монет лише з Bybit: ок")
