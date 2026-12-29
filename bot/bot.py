#!/usr/bin/env python3
"""Бот «багато малих шортів» для USDT-ф'ючерсів Binance. Правила — research/HYPOTHESES.md.

Режими (MODE): dry — без реальних ордерів (типово); testnet — тестова мережа Binance; live — реальні гроші.
Сетапи: S8 (фандинг повернувся до нуля після пампу), S1b (мінусовий фандинг + OI росте + ціна тримається), S5 (+20% за добу, OI падає).
Вхід: лімітка на LIM вище ціни сигналу, чекає LIM_WAIT_H годин. Одразу після виконання — стоп і тейк на біржі (закривають усю позицію).
Вихід по часу через HOLD_H годин. Пауза COOL_H годин на монету. Бот керує лише тими монетами, які відкрив сам.
Лонг L1 (окремо від шортів, вмикається лише командою /l1, вимикається /l1off): OI >= 40% капіталізації (до 11.12.2026 було 20%; SP2 у HYPOTHESES.md), ціна >= +86.5% від мінімуму 90 днів,
без пампу > +89.5% за 72 год у попередні 90 днів, оцінених шорт-ліквідацій зверху більше за 0.39 від лонг-ліквідацій знизу,
без позначки Binance Monitoring і без оголошеного делістингу (якщо делістинг оголосили під час угоди — закриття по ринку);
вхід по ринку, стоп 34% (L1_STOP; до 18.12.2026 було 30%), тейк +100% звичайною ліміткою в стакані, 30 діб. Розмір і ліміти: L1_USD (1500 з 29.12.2026; до того 750, до 11.12.2026 — 500), L1_MAX (8), L1_LEV (2).
Сам вимикається, якщо просадка від піку суми закритих угод L1 сягнула L1_KILL_USD ($3,400 з 29.12.2026, до того $1,700; з 24.12.2026 — лише просадка, правило «20 угод із середнім < 0» знято).
Шорт швидкого сплеску SQ (окремий потік, щосекунди; вмикається лише командою /sqz, вимикається /sqzoff): ціна за <= 25.5 хв пройшла
від +25% до +60% від закриття попередньої години, а OI за цей час виріс не більше ніж на 5% -> шорт по ринку, плече 1x, ізольована маржа
1.6× позиції (ліквідація далі за стоп), стоп +150%, тейк ліміткою на +30% від бази, до 7 діб. Розмір SQ_USD ($50), не більше SQ_MAX (2) угод.
Сам вимикається після SQ_KILL_LIQ (2) угод зі збитком понад 100% позиції або сумарного збитку SQ_KILL_USD ($150).
Ключі читаються тільки зі змінних середовища (файл /etc/altbot.env), у коді й журналах їх немає.
Папір WS2 (N3, без грошей): три правила з широкого пошуку 11.12.2026 — CR (шорт «натовп у лонгах»), PS (шорт «серійний памп, який продають
на споті»), LF (лонг «малий OI + підвищений фандинг»). Рахуються у фоні після щогодинного скану, пишуться в paper.jsonl; команда /paper.
Лонг LF наживо на малі гроші (з 11.12.2026, лише після /lf; вимкнути /lfoff): ті самі сигнали, що в паперового LF, $150 по ринку без плеча,
стоп 50%, тейк +100% ліміткою, 30 діб, до 16 позицій (з 18.12.2026; спершу 6, потім 12); одна монета — одна позиція на всі стратегії.
Зупиняється сам за просадки $1,100 від піку суми закритих угод LF (LF_KILL_USD; з 24.12.2026).
Шорт PS наживо (з 18.12.2026, лише після /ps; вимкнути /psoff): ті самі сигнали, що в паперового PS, $550 по ринку без плеча (до 24.12.2026 — $300),
стоп 50%, тейк 15% ліміткою, 14 діб, до 10 позицій; зупиняється сам за просадки $1,800 від піку суми закритих угод PS (PS_KILL_USD).
Шорт v2 (S1b) з 24.12.2026 вимкнено рішенням користувача (off S1b у стані; відкриті позиції доживають); повертає лише команда /v2.
Діагностика перезапусків (з 25.12.2026): раз на хвилину позначка «живий» (state/alive.json: час, памʼять), причина завершення (state/last_exit.txt);
під час старту в журнал пишеться, чим закінчився попередній запуск. На торгівлю не впливає.
Папір HL і HS (з 18.12.2026): лонг і шорт за складом власників (стрічка holdf.json), лише запис.
"""
import base64, calendar, hashlib, hmac, json, os, subprocess, sys, threading, time, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal, ROUND_DOWN

E = os.environ.get
MODE = E("MODE", "dry").lower()
CAPITAL = float(E("CAPITAL", "200"))            # максимум сумарних позицій, $
MAX_POS = int(E("MAX_POS", "12"))               # позицій і ліміток одночасно
TRADE_USD = float(E("TRADE_USD", "0")) or round(CAPITAL / MAX_POS, 2)
LEV = int(E("LEVERAGE", "2"))                   # плече ізольованої позиції (сума позицій усе одно <= CAPITAL)
DAILY_LOSS = (float(E("DAILY_LOSS", "0")) or round(CAPITAL * 0.05, 2)) * float(E("DAILY_LOSS_X", "2"))   # ×2 з 29.12.2026 разом із подвоєнням сум L1 / LF / PS (інакше один стоп L1 чи PS блокував би входи до кінця доби); зупинка нових входів при такому збитку за добу (UTC), $
STOP, TP, HOLD_H, COOL_H = float(E("STOP", "0.08")), float(E("TP", "0.12")), float(E("HOLD_H", "72")), float(E("COOL_H", "24"))
LIM, LIM_WAIT_H = float(E("LIM", "0.02")), float(E("LIM_WAIT_H", "6"))
FUND_MIN = float(E("FUND_MIN", "-0.15"))        # не шортити, якщо фандинг за інтервал нижчий (у %): з'їдає прибуток
MIN_QV = float(E("MIN_QV", "3000000"))
EXCLUDE = {x.strip().upper() + ("" if x.strip().upper().endswith("USDT") else "USDT") for x in E("EXCLUDE", "").split(",") if x.strip()}   # монети, якими торгуєш руками
DIR = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(DIR)
SDIR = E("BOT_STATE_DIR", os.path.join(DIR, "state"))
STATE = os.path.join(SDIR, "state.json")
TRADES = os.path.join(SDIR, "trades.jsonl")
LIVE_URL, TEST_URL = "https://fapi.binance.com", "https://demo-fapi.binance.com"
UA = {"User-Agent": "altbot/0.1"}
SKIP = {"BTCUSDT", "ETHUSDT", "USDCUSDT", "BTCDOMUSDT"}


def now():
    return int(time.time() * 1000)


RECENT = []
WATCH = []          # останній список спостереження зі скану
DELIST = []         # монети з оголошеним делістингом ф'ючерсу: (символ, ціна, час закриття)
NEWL = []           # нові ф'ючерси: (символ, ціна, час початку торгів)
ALLF = {}           # усі ф'ючерси зі скану: символ -> (ціна, час початку торгів)
UPB = []            # монети, якими щойно почали торгувати за вони на Upbit чи Bithumb: (символ ф'ючерсу, ціна, хвилин від старту, правило)
PAPER = os.path.join(SDIR, "paper.jsonl")   # паперові угоди (без грошей)
SIGNALS = os.path.join(SDIR, "signals.jsonl")   # усі сигнали сканів: і взяті, і пропущені (з причиною)
V2 = {"setups": ["S1b"], "max_oi": 11_000_000}   # правила v2: вмикаються лише командою /v2 (див. research/HYPOTHESES.md, 09.12.2026)
V2_KILL_DD = float(E("V2_KILL_DD", "3000"))   # зупинка шорта v2 (S1b): лише просадка від піку закритих угод, $ (найгірша в моделі $2,910; погоджено 24.12.2026 — правило «останні 30 угод» для S1b знято: у моделі воно спрацьовує ~19 разів на рік)
# Лонг L1 (research/HYPOTHESES.md, 10.12.2026, «кандидат A»; поріг OI/кап. піднято з 20% до 40% 11.12.2026, розділ SP2, за згодою користувача): OI >= 40% капіталізації в обігу, ціна >= +86.5% від мінімуму 90 днів,
# за 90 днів (без останнього тижня) не було росту > +89.5% за 72 год. Вхід по ринку, стоп 30%, тейк +100% (лімітка в стакані), 30 діб
# (рішення користувача 10.12.2026 після порівняння 14/30/60/90 днів). Вмикається лише командою /l1.
L1 = {"usd": float(E("L1_USD", "1500")), "max": int(E("L1_MAX", "8")), "lev": int(E("L1_LEV", "2")), "stop": float(E("L1_STOP", "0.34")),
      "tp": float(E("L1_TP", "1.0")), "hold_h": float(E("L1_HOLD_H", "720")), "om": float(E("L1_OM", "0.4")), "lo90": float(E("L1_LO90", "0.865")),
      "pump": float(E("L1_PUMP", "0.895")), "cool_h": float(E("L1_COOL_H", "168")), "kill_usd": float(E("L1_KILL_USD", "3400")),   # зупинка: просадка від піку закритих угод, $ (з 24.12.2026 — $1,700 при $750; з 29.12.2026 сума $1,500 і межа $3,400: рахунок ≈ $26k, рішення користувача «давай зробимо X2», ALC26)
      "liq": float(E("L1_LIQ", "0.39")),
      "ext_om": float(E("L1_EXT_OM", "0.4")), "ext_h": float(E("L1_EXT_H", "720"))}   # продовження: на кінець строку OI/кап ще >= ext_om → ще ext_h годин із тими самими стопом і тейком, один раз (L1X2, погоджено 11.12.2026; 0 — вимкнено)
# liq — фільтр теплової карти: шорт-ліквідацій зверху / лонг-ліквідацій знизу > 0.39 (погоджено 10.12.2026)
L1S = []            # сигнали лонгу L1 з останнього скану
# Три паперові правила з широкого пошуку WS2 (research/HYPOTHESES.md, розділ N3, 11.12.2026). БЕЗ ГРОШЕЙ: лише записи в paper.jsonl.
N3 = {"on": E("N3", "1") == "1", "cool_h": 168,
      "cr_crowd": 2.873, "cr_oi": 12.6e6,                      # CR шорт: лонг/шорт рахунків >= 2.873 (74% рахунків у лонгу) і OI >= $12.6 млн
      "ps_dtop": 0.2069, "ps_snet": -0.042, "ps_pumps": 3,     # PS шорт: топ-трейдери за добу +0.2069, спот продають (<= -4.2% обігу), >= 3 ростів на +50% за 90 днів
      "lf_oi": 3.454e6, "lf_cap": 102.3e6, "lf_fund": 0.287,   # LF лонг: OI <= $3.454 млн, капіталізація <= $102.3 млн, фандинг за 7 діб >= 0.287%
      "ta_lo": 0.5812, "ta_top": 3.171,                        # TA шорт (лише папір, NF-2 12.12.2026): ціна >= +58.12% над мінімумом 90 діб і лонг/шорт РАХУНКІВ топ-трейдерів >= 3.171
      "hl_fund": 0.03014, "hl_top1": 0.2017, "hl_age_d": 30,   # HL лонг (лише папір, HOLD2-S L19, 18.12.2026): фандинг за добу >= 0.03014% (вище звичайних 0.03%) і частка найбільшої адреси <= 20.17%
      "hs_toppos": 2.2634, "hs_dw": 0.011686}                  # HS шорт (лише папір, HOLD2-S S2, 18.12.2026): лонг/шорт ПОЗИЦІЙ топ-трейдерів >= 2.2634 і частка 10 найбільших гаманців без мітки за ~30 діб >= +1.1686 пп
N3_RULES = ("CR", "PS", "LF", "TA", "HL", "HS")
# Лонг LF наживо на малі гроші (рішення користувача 11.12.2026 11:56, research/HYPOTHESES.md, розділ LFL): ті самі сигнали, що й паперовий LF
# (OI <= $3.454 млн, капіталізація <= $102.3 млн, фандинг за 7 діб >= 0.287%), вхід по ринку, стоп 50%, тейк +100% (лімітка), 30 діб, БЕЗ плеча
# (за стопа 50% будь-яке плече ставить ліквідацію раніше за стоп). Вмикається лише командою /lf. Паперовий LF іде паралельно.
LF = {"usd": float(E("LF_USD", "300")), "max": int(E("LF_MAX", "16")), "lev": 1, "stop": 0.50, "tp": 1.0, "hold_h": 720.0, "cool_h": 168.0,   # 16 місць і зупинка −$800 з 18.12.2026 (B13, варіант E9; було 12 і −$600)
      "kill_usd": float(E("LF_KILL_USD", "2200")),   # зупинка: просадка від піку закритих угод, $ (з 24.12.2026 — $1,100 при $150; з 29.12.2026 сума $300 і межа $2,200, ALC26)
      "dil90": float(E("LF_DIL90", "0.109"))}    # фільтр розмивання (DIL, 11.12.2026, «забирай це»): монет в обігу за 90 діб стало більше на >= 10.9% → живий LF не входить; 0 — вимкнути
# Шорт PS наживо (рішення користувача 18.12.2026 10:59 «давай сміливий і погнали»; research/HYPOTHESES.md, B13, другий круг, варіант E9): ті самі сигнали, що й паперовий PS
# (>= 3 пампи +50% за 90 днів, топ-трейдери за добу додали лонгів, на споті продають), вхід по ринку БЕЗ плеча, стоп 50%, тейк 15% (лімітка), 14 діб.
# Без плеча ліквідація шорту — біля +95…100%, тобто далі за стоп. Вмикається лише командою /ps. Паперовий PS іде паралельно.
PSL = {"usd": float(E("PS_USD", "1100")), "max": int(E("PS_MAX", "10")), "lev": 1, "stop": 0.50, "tp": 0.15, "hold_h": 336.0, "cool_h": 168.0,
       "kill_usd": float(E("PS_KILL_USD", "3600"))}   # з 29.12.2026: 10 × $1,100, зупинка −$3,600 (ALC26, «X2»); з 24.12.2026 було: шорти — лише PS (v2 лишається вимкненим), 10 × $550, зупинка −$1,800 (ті самі ≈ 6.5 стопа, що й −$1,000 при $300)
SUP_URL = E("SUP_URL", "https://raw.githubusercontent.com/vasylnax/crypto-data/bt-sup/sup90.json")   # оновлює workflow supply-feed кожні 6 год
DIL = {"chk": 0, "t": 0, "g": None}


def dilution():
    """{монета: ріст кількості монет в обігу за 90 діб} або None, якщо файла немає чи він старший за 3 доби (тоді живий LF не входить)."""
    if now() - DIL["chk"] > 3 * 3600_000:
        DIL["chk"] = now()
        try:
            with urllib.request.urlopen(urllib.request.Request(SUP_URL, headers={"User-Agent": "altbot"}), timeout=15) as r:
                d = json.loads(r.read().decode())
            DIL["g"], DIL["t"], DIL["fl"] = d.get("g") or {}, int(d.get("t") or 0) * 1000, d.get("fl") or {}
        except Exception as e:  # noqa: BLE001
            log("розмивання: файл не отримано", type(e).__name__, str(e)[:80])
    return DIL["g"] if DIL["g"] is not None and now() - DIL["t"] <= 72 * 3600_000 else None
HOLD_URL = E("HOLD_URL", "https://raw.githubusercontent.com/vasylnax/crypto-data/bt-holdf/holdf.json")   # оновлює workflow coingecko-snapshot раз на добу (повний знімок)
HOLDF = {"chk": 0, "t": 0, "d": None}


def holders(fetch=None):
    """Склад власників для паперових правил HL і HS: {"g": {монета: [частка найбільшої адреси, частка 10 найбільших без мітки, частка бірж, адрес у списку]},
    "dw": {монета: зміна частки 10 найбільших без мітки за ~30 діб}} або None, якщо файла немає чи він старший за 3 доби (тоді ці правила мовчать)."""
    if fetch or now() - HOLDF["chk"] > 3 * 3600_000:
        HOLDF["chk"] = now()
        try:
            if fetch:
                d = fetch()
            else:
                with urllib.request.urlopen(urllib.request.Request(HOLD_URL, headers={"User-Agent": "altbot"}), timeout=15) as r:
                    d = json.loads(r.read().decode())
            HOLDF["d"], HOLDF["t"] = {"g": d.get("g") or {}, "dw": d.get("dw") or {}}, int(d.get("t") or 0) * 1000
        except Exception as e:  # noqa: BLE001
            log("власники: файл не отримано", type(e).__name__, str(e)[:80])
    return HOLDF["d"] if HOLDF["d"] is not None and now() - HOLDF["t"] <= 72 * 3600_000 else None
UNL_URL = E("UNL_URL", "https://raw.githubusercontent.com/vasylnax/crypto-data/bt-unlf/unl_next.json")   # оновлює workflow unlock-feed раз на добу
UNLF = {"chk": 0, "ev": []}
UNL_MIN = 0.10      # правило UN: розблокування понад 10% від уже розблокованої кількості


def unlocks(fetch=None):
    """Найближчі розблокування [{s, day, pct, cat}] із файла unl_next.json (оновлення не частіше ніж раз на 3 год). Файла немає чи він старший за 4 доби — порожньо."""
    if fetch or now() - UNLF["chk"] > 3 * 3600_000:
        UNLF["chk"] = now()
        try:
            if fetch:
                d = fetch()
            else:
                with urllib.request.urlopen(urllib.request.Request(UNL_URL, headers={"User-Agent": "altbot"}), timeout=15) as r:
                    d = json.loads(r.read().decode())
            UNLF["ev"] = (d.get("ev") or []) if now() - int(d.get("updated") or 0) <= 96 * 3600_000 else []
        except Exception as e:  # noqa: BLE001
            log("розблокування: файл не отримано", type(e).__name__, str(e)[:80])
    return UNLF["ev"]


def unl_starts(fetch=None):
    """Правило UN (папір): шорт за 7 діб до разового розблокування > 10% (вхід у перші 6 год доби D−6, тобто одразу після закриття дня D−7), вихід через 10 діб (закриття D+3).
    Викликати ПІСЛЯ upbit_starts (той очищає UPB). Потрібен ф'ючерс старший за 30 діб."""
    t = now()
    for e in unlocks(fetch):
        try:
            s, t_in, pct = e["s"], (int(e["day"]) - 6 * 86400) * 1000, float(e["pct"])
        except Exception:  # noqa: BLE001
            continue
        if pct >= UNL_MIN and 0 <= t - t_in < 6 * 3600_000 and s in ALLF and ALLF[s][1] < t - 30 * 86400_000:
            UPB.append((s, ALLF[s][0], round(pct * 100, 1), "UN"))


N3_NAMES = {"CR": "шорт «натовп у лонгах»", "PS": "шорт «серійний памп, який продають на споті»", "LF": "лонг «малий OI + підвищений фандинг»", "TA": "шорт «далеко над дном, топ-трейдери в лонгах»", "HL": "лонг «фандинг вищий за звичайний, немає одного великого власника»", "HS": "шорт «топи в лонгах, великі гаманці добирають»"}
SCAN = {}           # дані останнього скану для паперових правил N3: syms, tick, info, dk
N3T = [None]        # фоновий потік N3
SPOT_URL = "https://api.binance.com"
L1_EXCL = {"PAXGUSDT", "XAUTUSDT"}
# Шорт швидкого сплеску SQ (research/HYPOTHESES.md, 10.12.2026, SQZ4–SQZ5; рішення користувача «тест на меншу суму»).
# База — остання ціна попередньої години. Епізод: ціна >= base × 1.25; вхід, якщо за <= fast_min хв ціна дійшла до base × 1.6 і OI
# (5-хвилинна історія) від початку години виріс не більше ніж на oi_max. Захисні відхилення від перевірки: не входимо, якщо ціна вже
# > base × max_over (втекла) або < base × min_in (сплеск згас), монета молодша за 30 днів, з оголошеним делістингом чи позначкою Monitoring.
SQ = {"usd": float(E("SQ_USD", "50")), "margin_x": float(E("SQ_MARGIN_X", "1.6")), "max": int(E("SQ_MAX", "2")), "lo": 1.25, "hi": 1.6,
      "fast_min": float(E("SQ_FAST_MIN", "25.5")), "oi_max": float(E("SQ_OI_MAX", "0.05")), "tp_base": 1.3, "stop": float(E("SQ_STOP", "1.5")),
      "hold_h": float(E("SQ_HOLD_H", "168")), "cool_h": 72, "max_over": 2.0, "min_in": 1.4, "kill_liq": int(E("SQ_KILL_LIQ", "2")),
      "kill_usd": float(E("SQ_KILL_USD", "150")), "poll": float(E("SQ_POLL", "1.0"))}


def log(*a):
    line = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()) + " " + " ".join(str(x) for x in a)
    RECENT.append(line[:400]); del RECENT[:-120]
    print(line, flush=True)


ALIVE = os.path.join(SDIR, "alive.json")          # позначка «процес живий»: час останнього кола і памʼять — для розбору причин перезапуску
EXITF = os.path.join(SDIR, "last_exit.txt")       # причина завершення, якщо процес устиг її записати


def mem_mb():
    """(памʼять процесу, вільна памʼять сервера) у МБ; (None, None), якщо недоступно."""
    rss = avail = None
    try:
        with open("/proc/self/status") as f:
            for ln in f:
                if ln.startswith("VmRSS:"):
                    rss = int(ln.split()[1]) // 1024
        with open("/proc/meminfo") as f:
            for ln in f:
                if ln.startswith("MemAvailable:"):
                    avail = int(ln.split()[1]) // 1024
    except Exception:  # noqa: BLE001
        pass
    return rss, avail


def beat():
    """Раз на хвилину: позначка «живий». Ніколи не кидає винятків — діагностика не має права зупинити торгівлю."""
    try:
        rss, avail = mem_mb(); tmp = ALIVE + ".tmp"
        with open(tmp, "w") as f:
            json.dump({"born": BORN, "t": time.time(), "rss": rss, "avail": avail}, f)
        os.replace(tmp, ALIVE)
    except Exception:  # noqa: BLE001
        pass


def note_exit(why):
    """Записати причину завершення (оновлення, сигнал зупинки, помилка) — її прочитає наступний запуск. Ніколи не кидає винятків."""
    try:
        with open(EXITF, "w") as f:
            f.write("%d %s" % (time.time(), str(why)[:400]))
    except Exception:  # noqa: BLE001
        pass


def prev_exit():
    """Один рядок: чим закінчився попередній запуск; порожньо, якщо даних немає. Ніколи не кидає винятків."""
    try:
        try:
            with open(ALIVE) as f:
                a = json.load(f)
        except Exception:  # noqa: BLE001
            a = None
        try:
            with open(EXITF) as f:
                t, why = f.read().split(" ", 1)
            t = float(t)
        except Exception:  # noqa: BLE001
            t, why = 0.0, ""
        try:
            os.remove(EXITF)
        except OSError:
            pass
        if not a:
            return ("причина — %s (позначки «живий» ще не було)" % why) if why else ""
        last = float(a.get("t") or 0); born = float(a.get("born") or last); gap = time.time() - last
        head = "працював %.1f год; памʼять бота %s МБ, вільно на сервері %s МБ; остання позначка %d с тому" % ((last - born) / 3600, a.get("rss"), a.get("avail"), gap)
        if why and t >= born:
            return "%s; причина — %s" % (head, why)
        try:
            with open("/proc/uptime") as f:
                sysup = float(f.read().split()[0])
        except Exception:  # noqa: BLE001
            sysup = None
        if sysup is not None and sysup < gap:
            return "%s; причина — сервер перезавантажився (працює %.0f хв)" % (head, sysup / 60)
        return "%s; причина не записана — процес убито без попередження (найчастіше це брак памʼяті на сервері)" % head
    except Exception:  # noqa: BLE001
        return ""


class Publisher:
    """Викладає журнал бота (без ключів) у гілку bot-log репозиторію, щоб його можна було аналізувати. Потрібен GH_TOKEN."""
    def __init__(self):
        self.tok, self.repo, self.branch = E("GH_TOKEN"), E("GH_REPO", "vasylnax/crypto-data"), "bot-log"
        self.ready, self.sent = False, {}

    def _gh(self, method, path, body=None):
        req = urllib.request.Request("https://api.github.com/repos/" + self.repo + path, method=method,
                                     data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Authorization": "Bearer " + self.tok, "Accept": "application/vnd.github+json", "Content-Type": "application/json", "User-Agent": "altbot"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read().decode() or "{}")

    def _put(self, name, text):
        h = hashlib.sha1(text.encode()).hexdigest()
        if self.sent.get(name) == h:
            return
        path = "/contents/botlog/" + name
        try:
            sha = self._gh("GET", path + "?ref=" + self.branch).get("sha")
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            sha = None
        body = {"message": "bot log " + time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime()), "branch": self.branch,
                "content": base64.b64encode(text.encode()).decode()}
        if sha:
            body["sha"] = sha
        self._gh("PUT", path, body); self.sent[name] = h

    def push(self, files):
        if not self.tok:
            return
        try:
            if not self.ready:
                try:
                    self._gh("GET", "/git/ref/heads/" + self.branch)
                except urllib.error.HTTPError as e:
                    if e.code != 404:
                        raise
                    sha = self._gh("GET", "/git/ref/heads/main")["object"]["sha"]
                    self._gh("POST", "/git/refs", {"ref": "refs/heads/" + self.branch, "sha": sha})
                self.ready = True
            for name, text in files.items():
                self._put(name, text)
        except Exception as e:  # noqa: BLE001
            log("журнал не викладено:", type(e).__name__, getattr(e, "code", ""))


class ApiError(Exception):
    def __init__(self, code, msg):
        super().__init__("%s %s" % (code, msg)); self.code = code; self.msg = msg


class Api:
    """Публічні й підписані запити. Підпис HMAC-SHA256; ключі лише зі змінних середовища."""
    def __init__(self, base, key=None, secret=None):
        self.base, self.key, self.secret, self.dt = base, key, (secret or "").encode(), 0

    def _req(self, method, path, params=None, signed=False, timeout=15, _again=True):
        p = dict(params or {})
        if signed:
            p["timestamp"] = now() + self.dt; p["recvWindow"] = 10000
        q = urllib.parse.urlencode(p)
        if signed:
            q += "&signature=" + hmac.new(self.secret, q.encode(), hashlib.sha256).hexdigest()
        url = self.base + path + ("?" + q if q else "")
        h = dict(UA)
        if self.key:
            h["X-MBX-APIKEY"] = self.key
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=h, method=method), timeout=timeout) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            try:
                b = json.loads(e.read().decode()); err = ApiError(b.get("code"), b.get("msg"))
            except Exception:  # noqa: BLE001
                err = ApiError(e.code, "http error")
            if signed and _again and err.code == -1021:      # час запиту поза вікном біржі (годинник розійшовся або запит запізнився): біржа запит відхилила, тож звіряю час і повторюю один раз
                try:
                    self.sync_time()
                except Exception:  # noqa: BLE001
                    pass
                return self._req(method, path, params, signed, timeout, _again=False)
            raise err

    def pub(self, path, **p):
        return self._req("GET", path, p)

    def get(self, path, **p):
        return self._req("GET", path, p, True)

    def post(self, path, **p):
        return self._req("POST", path, p, True)

    def delete(self, path, **p):
        return self._req("DELETE", path, p, True)

    def sync_time(self):
        self.dt = int(self.pub("/fapi/v1/time")["serverTime"]) - now()


class LiveBroker:
    """Реальні ордери (testnet або live)."""
    def __init__(self, api):
        self.a = api

    def check(self):
        self.a.sync_time()
        if self.a.get("/fapi/v1/positionSide/dual").get("dualSidePosition"):
            raise SystemExit("На акаунті ввімкнено Hedge Mode. Бот працює лише в One-way Mode — перемкни в налаштуваннях ф'ючерсів.")

    def prepare(self, sym, lev=None):
        try:
            self.a.post("/fapi/v1/marginType", symbol=sym, marginType="ISOLATED")
        except ApiError as e:
            if e.code != -4046:
                raise
        self.a.post("/fapi/v1/leverage", symbol=sym, leverage=lev or LEV)

    def _fill(self, sym, o):
        """Справжня середня ціна виконання ринкової заявки. Біржа часто повертає avgPrice = 0 одразу після заявки (11.12.2026: усі лонги L1 і шорт SQ
        записались за ціною сигналу, а не виконання; різниця до 1.8%) — тоді рахуємо з cumQuote або перепитуємо заявку."""
        for k in range(4):
            q = float(o.get("executedQty") or 0); avg = float(o.get("avgPrice") or 0)
            if not avg > 0 and q > 0 and float(o.get("cumQuote") or 0) > 0:
                avg = float(o["cumQuote"]) / q
            if (avg > 0 and q > 0) or k == 3 or not o.get("orderId"):
                return float("%.8g" % avg), q
            time.sleep(0.4)
            try:
                o = self.a.get("/fapi/v1/order", symbol=sym, orderId=o["orderId"])
            except Exception:  # noqa: BLE001
                return avg, q

    def market_buy(self, sym, qty):
        """Лонг по ринку. Повертає (середня ціна, виконана кількість)."""
        return self._fill(sym, self.a.post("/fapi/v1/order", symbol=sym, side="BUY", type="MARKET", quantity=qty, newOrderRespType="RESULT"))

    def limit_sell(self, sym, qty, price, cid):
        return self.a.post("/fapi/v1/order", symbol=sym, side="SELL", type="LIMIT", timeInForce="GTC", quantity=qty, price=price,
                           newClientOrderId=cid)["orderId"]

    def order(self, sym, oid):
        o = self.a.get("/fapi/v1/order", symbol=sym, orderId=oid)
        return {"status": o["status"], "filled": float(o["executedQty"]), "avg": float(o.get("avgPrice") or 0)}

    def cancel(self, sym, oid):
        try:
            self.a.delete("/fapi/v1/order", symbol=sym, orderId=oid)
        except ApiError as e:
            if e.code != -2011:
                raise

    def positions(self):
        """Усі ненульові позиції акаунта одним запитом: {монета: кількість} (шорт — від'ємна)."""
        for path in ("/fapi/v3/positionRisk", "/fapi/v2/positionRisk"):
            try:
                return {p["symbol"]: float(p["positionAmt"]) for p in self.a.get(path)
                        if p.get("positionSide", "BOTH") == "BOTH" and float(p["positionAmt"]) != 0}
            except ApiError as e:
                if e.code not in (404, -5000):
                    raise
        return {}

    def protect(self, sym, kind, trigger, qty, side="BUY"):
        """kind: STOP_MARKET або TAKE_PROFIT_MARKET; side: BUY закриває шорт, SELL — лонг. Закриває ТІЛЬКИ кількість бота (reduceOnly)."""
        return self.a.post("/fapi/v1/algoOrder", algoType="CONDITIONAL", symbol=sym, side=side, type=kind, triggerPrice=trigger,
                           quantity=qty, reduceOnly="true", workingType="CONTRACT_PRICE")["algoId"]

    def protect_state(self, sym, ids):
        """'open' — обидва захисні ордери стоять; 'done' — один спрацював (позицію бота закрито); 'lost' — ордер зник (скасували вручну)."""
        if not ids:
            return "lost"
        live = {o["algoId"] for o in self.a.get("/fapi/v1/openAlgoOrders", symbol=sym)}
        if all(i in live for i in ids):
            return "open"
        for i in ids:
            if i not in live:
                try:
                    if self.a.get("/fapi/v1/algoOrder", algoId=i).get("algoStatus") in ("TRIGGERED", "FINISHED"):
                        return "done"
                except ApiError:
                    pass
        return "lost"

    def cancel_protect(self, sym, ids):
        """Скасовує лише власні захисні ордери бота (за їхніми номерами)."""
        for i in ids or []:
            try:
                self.a.delete("/fapi/v1/algoOrder", algoId=i)
            except ApiError:
                pass

    def market_close(self, sym, qty, side="BUY"):
        self.a.post("/fapi/v1/order", symbol=sym, side=side, type="MARKET", quantity=qty, reduceOnly="true")

    def limit_close(self, sym, qty, price, side="SELL"):
        """Тейк звичайною ліміткою в стакані (reduceOnly): виконується саме за цією ціною, щойно ціна до неї дійде."""
        return self.a.post("/fapi/v1/order", symbol=sym, side=side, type="LIMIT", timeInForce="GTC", quantity=qty, price=price, reduceOnly="true")["orderId"]

    def market_sell(self, sym, qty):
        self.a.post("/fapi/v1/order", symbol=sym, side="SELL", type="MARKET", quantity=qty)

    def market_short(self, sym, qty):
        """Шорт по ринку. Повертає (середня ціна, виконана кількість)."""
        return self._fill(sym, self.a.post("/fapi/v1/order", symbol=sym, side="SELL", type="MARKET", quantity=qty, newOrderRespType="RESULT"))

    def add_margin(self, sym, usd):
        """Додає маржу до ізольованої позиції (ліквідація відсувається далі)."""
        self.a.post("/fapi/v1/positionMargin", symbol=sym, amount="%.2f" % usd, type=1)

    def net_usd(self, sym, since):
        inc = self.a.get("/fapi/v1/income", symbol=sym, startTime=since, limit=1000)
        return sum(float(x["income"]) for x in inc if x.get("asset", "USDT") == "USDT")

    def balance(self):
        for b in self.a.get("/fapi/v3/balance"):
            if b["asset"] == "USDT":
                return float(b["balance"]), float(b["availableBalance"])
        return 0.0, 0.0

    def upnl(self):
        """Нереалізований результат відкритих позицій за монетами (лише читання; для /status)."""
        for path in ("/fapi/v3/positionRisk", "/fapi/v2/positionRisk"):
            try:
                return {p["symbol"]: float(p.get("unRealizedProfit") or 0) for p in self.a.get(path)
                        if p.get("positionSide", "BOTH") == "BOTH" and float(p["positionAmt"]) != 0}
            except ApiError as e:
                if e.code not in (404, -5000):
                    raise
        return {}


class DryBroker:
    """Холостий режим: ордери не надсилаються, виконання моделюється за поточною ціною."""
    def __init__(self, api, st):
        self.a, self.st = api, st
        st.setdefault("dry", {"orders": {}, "pos": {}, "seq": 0})

    def check(self): pass
    def prepare(self, sym, lev=None): pass

    def market_buy(self, sym, qty):
        px = self.px(sym)
        self.st["dry"]["pos"][sym] = {"amt": float(qty), "entry": px, "t": now(), "prot": {}}
        return px, float(qty)

    def market_short(self, sym, qty):
        px = self.px(sym)
        self.st["dry"]["pos"][sym] = {"amt": -float(qty), "entry": px, "t": now(), "prot": {}}
        return px, float(qty)

    def add_margin(self, sym, usd): pass

    def px(self, sym):
        return float(self.a.pub("/fapi/v1/ticker/price", symbol=sym)["price"])

    def limit_sell(self, sym, qty, price, cid):
        d = self.st["dry"]; d["seq"] += 1
        d["orders"][str(d["seq"])] = {"s": sym, "qty": float(qty), "price": float(price), "status": "NEW"}
        return d["seq"]

    def order(self, sym, oid):
        o = self.st["dry"]["orders"][str(oid)]
        if o.get("close"):
            return {"status": o["status"], "filled": o["qty"] if o["status"] == "FILLED" else 0.0, "avg": o["price"]}
        if o["status"] == "NEW" and self.px(sym) >= o["price"]:
            o["status"] = "FILLED"
            self.st["dry"]["pos"][sym] = {"amt": -o["qty"], "entry": o["price"], "t": now(), "prot": {}}
        return {"status": o["status"], "filled": o["qty"] if o["status"] == "FILLED" else 0.0, "avg": o["price"]}

    def cancel(self, sym, oid):
        o = self.st["dry"]["orders"].get(str(oid))
        if o and o["status"] == "NEW":
            o["status"] = "CANCELED"

    def limit_close(self, sym, qty, price, side="SELL"):
        d = self.st["dry"]; d["seq"] += 1
        d["orders"][str(d["seq"])] = {"s": sym, "qty": float(qty), "price": float(price), "status": "NEW", "close": True, "side": side}
        return d["seq"]

    def positions(self):
        out = {}
        for sym, p in self.st["dry"]["pos"].items():
            if p["amt"] == 0:
                continue
            px = self.px(sym); pr = p["prot"]; lg = p["amt"] > 0
            lim = [o for o in self.st["dry"]["orders"].values() if o.get("close") and o["s"] == sym and o["status"] == "NEW"
                   and ((lg and o.get("side", "SELL") == "SELL" and px >= o["price"]) or (not lg and o.get("side") == "BUY" and px <= o["price"]))]
            if lim:
                lim[0]["status"] = "FILLED"; self._close(sym, lim[0]["price"]); continue
            hs = pr.get("STOP_MARKET") and (px <= pr["STOP_MARKET"] if lg else px >= pr["STOP_MARKET"])
            ht = pr.get("TAKE_PROFIT_MARKET") and (px >= pr["TAKE_PROFIT_MARKET"] if lg else px <= pr["TAKE_PROFIT_MARKET"])
            hit = pr["STOP_MARKET"] if hs else pr["TAKE_PROFIT_MARKET"] if ht else None
            if hit:
                self._close(sym, hit)
            else:
                out[sym] = p["amt"]
        return out

    def protect_state(self, sym, ids):
        return "open"

    def _close(self, sym, px):
        p = self.st["dry"]["pos"][sym]
        q = abs(p["amt"])
        sgn = 1 if p["amt"] > 0 else -1
        p["net"] = sgn * (px - p["entry"]) * q - q * (p["entry"] * 0.0002 + px * 0.0005)      # комісії: вхід ліміткою, вихід по ринку
        p["amt"] = 0.0; p["exit"] = px

    def protect(self, sym, kind, trigger, qty, side="BUY"):
        px = self.px(sym); trigger = float(trigger); lg = side == "SELL"
        if (kind == "STOP_MARKET" and (px <= trigger if lg else px >= trigger)) or (kind == "TAKE_PROFIT_MARKET" and (px >= trigger if lg else px <= trigger)):
            raise ApiError(-2021, "Order would immediately trigger.")
        self.st["dry"]["pos"][sym]["prot"][kind] = trigger
        return 0

    def cancel_protect(self, sym, ids):
        p = self.st["dry"]["pos"].get(sym)
        if p:
            p["prot"] = {}

    def market_close(self, sym, qty, side="BUY"):
        self._close(sym, self.px(sym))

    def net_usd(self, sym, since):
        return self.st["dry"]["pos"].get(sym, {}).get("net", 0.0)

    def balance(self):
        return CAPITAL, CAPITAL


def rnd(x, step):
    step = Decimal(str(step))
    return str((Decimal(str(x)) / step).to_integral_value(rounding=ROUND_DOWN) * step)


_SPOT = {"t": 0, "set": None}


def spot_set():
    """Монети, що мають спот на Binance (оновлюється раз на добу). None, якщо список недоступний."""
    if time.time() - _SPOT["t"] > 86400:
        _SPOT["t"] = time.time()
        try:
            with urllib.request.urlopen(urllib.request.Request("https://api.binance.com/api/v3/exchangeInfo?permissions=SPOT", headers=UA), timeout=30) as r:
                d = json.loads(r.read().decode())
            _SPOT["set"] = {x["baseAsset"] for x in d["symbols"] if x.get("quoteAsset") == "USDT" and x.get("status") == "TRADING"}
        except Exception as e:  # noqa: BLE001
            log("список споту недоступний:", type(e).__name__)
    return _SPOT["set"]


def has_spot(sym, spots):
    b = sym[:-4]
    for pre in ("1000000", "1000", "1M"):
        if b.startswith(pre):
            b = b[len(pre):]
    return b in spots


THICK = 0.03        # стакан «товстий»: і продавців, і покупців у межах 5% більше ніж 3% добового обсягу


def book(api, s, qv):
    """Знімок стакана: imb2 = продавці/покупці в межах 2% від ціни; a5v, b5v = глибина в межах 5% до добового обсягу.
    Лише для журналу і списку спостереження — на угоди не впливає."""
    try:
        d = api.pub("/fapi/v1/depth", symbol=s, limit=1000)
        bb = [(float(p), float(q)) for p, q in d["bids"]]; aa = [(float(p), float(q)) for p, q in d["asks"]]
        mid = (bb[0][0] + aa[0][0]) / 2
        def side(rows, pct):
            return sum(p * q for p, q in rows if abs(p / mid - 1) <= pct)
        a2, b2, a5, b5 = side(aa, 0.02), side(bb, 0.02), side(aa, 0.05), side(bb, 0.05)
        full = abs(aa[-1][0] / mid - 1) >= 0.05 and abs(bb[-1][0] / mid - 1) >= 0.05   # чи знімок дістає до 5%
        return {"imb2": round(a2 / b2, 2) if b2 > 0 else None, "a5v": round(a5 / qv, 4) if qv > 0 else None,
                "b5v": round(b5 / qv, 4) if qv > 0 else None, "full5": full, "a2": round(a2), "b2": round(b2)}
    except Exception:  # noqa: BLE001
        return {}


def scan(api):
    """Шукає сигнали на закритті години. Повертає (сигнали, режим). Логіка та сама, що в перевірці на історії."""
    info = {}
    for s in api.pub("/fapi/v1/exchangeInfo")["symbols"]:
        if s.get("status") != "TRADING" or s.get("contractType") != "PERPETUAL" or s.get("quoteAsset") != "USDT":
            continue
        if s.get("underlyingType") not in (None, "COIN"):
            continue
        f = {x["filterType"]: x for x in s["filters"]}
        info[s["symbol"]] = {"tick": f["PRICE_FILTER"]["tickSize"], "step": f["LOT_SIZE"]["stepSize"],
                             "delist": int(s.get("deliveryDate") or 4133404800000) < now() + 365 * 86400_000,   # оголошено делістинг
                             "dd": int(s.get("deliveryDate") or 4133404800000),
                             "onboard": int(s.get("onboardDate") or 0),
                             "min_notional": float(f.get("MIN_NOTIONAL", {}).get("notional", 5))}
    tick = {t["symbol"]: t for t in api.pub("/fapi/v1/ticker/24hr")}
    syms = [s for s in info if s in tick and float(tick[s]["quoteVolume"]) >= MIN_QV and s not in SKIP and s not in EXCLUDE]
    DELIST[:] = [(s, float(tick[s]["lastPrice"]), info[s]["dd"]) for s in info if info[s]["delist"] and s in tick and float(tick[s]["lastPrice"]) > 0]
    NEWL[:] = [(s, float(tick[s]["lastPrice"]), info[s]["onboard"]) for s in info if info[s]["onboard"] > now() - 48 * 3600_000 and s in tick and float(tick[s]["lastPrice"]) > 0]
    ALLF.clear(); ALLF.update({s: (float(tick[s]["lastPrice"]), info[s]["onboard"]) for s in info if s in tick and float(tick[s]["lastPrice"]) > 0 and not info[s]["delist"]})
    def daily(s):
        try:
            return s, api.pub("/fapi/v1/klines", symbol=s, interval="1d", limit=91)
        except Exception:  # noqa: BLE001
            return s, []
    with ThreadPoolExecutor(8) as ex:
        dk = dict(ex.map(daily, syms + ["BTCUSDT"]))
    bc = [float(x[4]) for x in dk.get("BTCUSDT", [])]
    btc_up = len(bc) >= 50 and bc[-1] > sum(bc[-50:]) / 50
    base_brk, n, pre, wl, serial = 0, 0, [], {}, {}
    for s in syms:
        d = dk.get(s) or []
        if len(d) < 30:
            continue
        px = float(tick[s]["lastPrice"]); lo90 = min(float(x[3]) for x in d); hi20 = max(float(x[2]) for x in d[-21:-1])
        n += 1; base_brk += px > hi20 and px / lo90 - 1 < 0.4
        r7 = px / float(d[-8][4]) - 1
        if r7 >= 0.25 or float(tick[s]["priceChangePercent"]) >= 15:
            pre.append(s)
        rng3 = max(float(x[2]) for x in d[-3:]) / min(float(x[3]) for x in d[-3:]) - 1
        if px / lo90 - 1 > 1.0 or rng3 > 0.4:
            wl[s] = (round(px / lo90 - 1, 2), round(rng3, 2))
            for i in range(len(d) - 8, 0, -1):                            # «серійна»: +100% за 3 доби вже було за 90 днів (старше 7 днів)
                c0 = float(d[i][4])
                if c0 > 0 and c0 / float(d[i - 1][4]) - 1 < 0.2 and max(float(x[2]) for x in d[i + 1:i + 4]) / c0 - 1 >= 1.0:
                    serial[s] = len(d) - 1 - i; break
    prem = {x["symbol"]: float(x.get("lastFundingRate") or 0) * 100 for x in api.pub("/fapi/v1/premiumIndex")}
    pre = sorted(set(pre) | {s for s in syms if prem.get(s, 0) <= -0.04}, key=lambda s: -float(tick[s]["quoteVolume"]))[:80]
    wpre = [s for s in sorted(wl, key=lambda s: -float(tick[s]["quoteVolume"])) if s not in pre][:40]
    l1_scan(api, syms, dk, tick, info)
    SCAN.clear(); SCAN.update(syms=list(syms), tick=tick, info=info, dk=dk)
    spots = spot_set(); watch = []
    breadth = base_brk / n if n else 0.0
    regime = {"btc_up": btc_up, "breadth": round(breadth, 3), "shorts_on": not (btc_up and breadth >= 0.10), "universe": n}
    def detail(s):
        try:
            return s, (api.pub("/fapi/v1/klines", symbol=s, interval="1h", limit=200),
                       api.pub("/futures/data/openInterestHist", symbol=s, period="1h", limit=80),
                       api.pub("/fapi/v1/fundingRate", symbol=s, limit=30))
        except Exception:  # noqa: BLE001
            return s, None
    sigs = []
    with ThreadPoolExecutor(6) as ex:
        for s, v in ex.map(detail, pre + wpre):
            if not v:
                continue
            k, oi, fh = v
            try:                                                          # список спостереження: «кандидати на ракету» (не сигнал)
                oo = [float(x["sumOpenInterest"]) for x in oi]
                if s in wl and len(oo) >= 73 and oo[-73] > 0:
                    oi72 = oo[-1] / oo[-73] - 1; fl, rg = wl[s]
                    nospot = spots is not None and not has_spot(s, spots)
                    kind = "A" if (nospot and oi72 >= 0.30 and fl > 1.0) else "B" if (oi72 >= 0.30 and rg > 0.4) else None
                    bk = book(api, s, float(tick[s]["quoteVolume"])) if kind else {}
                    if kind and (bk.get("a5v") or 0) > THICK and (bk.get("b5v") or 0) > THICK:
                        kind = None                                       # товстий стакан: ракети в 6 разів рідші за норму
                    if kind and not serial.get(s):
                        kind = None                                       # у списку лише серійні (рішення користувача 08.12.2026)
                    if kind:
                        watch.append({"s": s, "kind": kind, "a5v": bk.get("a5v"), "b5v": bk.get("b5v"), "serial": serial.get(s), "delist": bool(info[s].get("delist")), "hi72": max([float(x[2]) for x in k if int(x[6]) < now()][-72:] or [0]), "px": float(tick[s]["lastPrice"]), "oi72": round(oi72, 2), "from_lo": fl, "rng3": rg,
                                      "nospot": nospot, "f": round(prem.get(s, 0), 4)})
            except Exception:  # noqa: BLE001
                pass
            if s not in pre:
                continue
            k = [x for x in k if int(x[6]) < now()]                      # лише закриті години
            if len(k) < 170 or len(oi) < 25 or not fh:
                continue
            cl = [float(x[4]) for x in k]
            r24, r168 = cl[-1] / cl[-25] - 1, cl[-1] / cl[-169] - 1
            o = [float(x["sumOpenInterest"]) for x in oi]
            oi24, oi6 = o[-1] / o[-25] - 1, o[-1] / o[-7] - 1
            oiusd = float(oi[-1].get("sumOpenInterestValue") or 0) or o[-1] * cl[-1]
            sup_ = float(oi[-1].get("CMCCirculatingSupply") or 0)       # OI / монет в обігу — лише в журнал (AUD-1, 11.12.2026: на історії шорти v2 з OI/кап >= 0.20 слабші)
            t_last = int(fh[-1]["fundingTime"])
            f72 = [float(x["fundingRate"]) * 100 for x in fh if int(x["fundingTime"]) >= t_last - 72 * 3600_000]
            f = float(fh[-1]["fundingRate"]) * 100
            fint = round((int(fh[-1]["fundingTime"]) - int(fh[-2]["fundingTime"])) / 3600_000) if len(fh) > 1 else None   # годин між виплатами
            tags = []
            if min(f72) < -0.03 and f >= 0 and r168 >= 0.30:
                tags.append("S8")
            if f <= -0.05 and oi24 >= 0.15 and r24 >= 0:
                tags.append("S1b")
            if r24 >= 0.20 and oi6 <= -0.10:
                tags.append("S5")
            if tags and f >= FUND_MIN:
                sigs.append(dict(info[s], s=s, tags=tags, px=cl[-1], f=round(f, 4), r24=round(r24, 3), r168=round(r168, 3),
                                 oi24=round(oi24, 3), oi6=round(oi6, 3), oiusd=round(oiusd), fint=fint, om=round(o[-1] / sup_, 4) if sup_ > 0 else None,
                                 **book(api, s, float(tick[s]["quoteVolume"]))))
    WATCH[:] = watch
    return sigs, regime


# ---- паперовий облік (без грошей): перевірка ідей на живих цінах. Правила зафіксовані 08.12.2026, див. research/HYPOTHESES.md
PAPER_RULES = {
    "DL": {"side": -1, "stop": 0.30, "trail": 0, "hold": 10 ** 6, "fee": 0.002},      # шорт після оголошення делістингу, до кінця торгів
    "NL": {"side": -1, "stop": 0.08, "tp": 0.12, "trail": 0, "hold": 72, "fee": 0.001},  # новий ф'ючерс: шорт через 24 год після початку торгів
    "UP": {"side": -1, "stop": 0.15, "tp": 0.15, "trail": 0, "hold": 24, "fee": 0.0025},  # старт торгів KRW-пари на Upbit: шорт ф'ючерсу (HYPOTHESES.md, 09.12.2026; фандинг у результат не входить)
    "BH": {"side": -1, "stop": 0.15, "tp": 0.15, "trail": 0, "hold": 24, "fee": 0.0025},  # те саме для Bithumb (ефект удвічі слабший: +1.5…1.8% проти +2.7…2.9%)
    "SL": {"side": -1, "stop": 0.50, "tp": 0, "trail": 0, "hold": 168, "fee": 0.0025, "slip": 0.003},  # старт спот-торгів на Binance для монети з ф'ючерсом: шорт через 1 год, 7 діб (HYPOTHESES.md, SL, 11.12.2026; фандинг додається при закритті)
    "UN": {"side": -1, "stop": 0.30, "tp": 0, "trail": 0, "hold": 240, "fee": 0.0025, "slip": 0.003},  # шорт за 7 діб до розблокування > 10%, вихід через 3 доби після (HYPOTHESES.md, UNL, 10.12.2026; фандинг додається при закритті)
    "SD": {"side": 1, "stop": 0.10, "trail": 0.25, "hold": 168, "fee": 0.001},         # серійна: лімітка -5% від ціни сигналу, чекати 24 год
    "SB": {"side": 1, "stop": 0.15, "trail": 0.30, "hold": 168, "fee": 0.001},         # серійна: пробій максимуму 72 год +1%, чекати 24 год
    # WS2 / N3 (11.12.2026): комісія 0.25%, на стопі ще 0.3%, фандинг додається окремо (pnl_f_pct)
    "CR": {"side": -1, "stop": 0.50, "tp": 0.50, "trail": 0, "hold": 720, "fee": 0.0025, "slip": 0.003, "fund": True},
    "PS": {"side": -1, "stop": 0.50, "tp": 0.15, "trail": 0, "hold": 336, "fee": 0.0025, "slip": 0.003, "fund": True},
    "LF": {"side": 1, "stop": 0.50, "tp": 1.00, "trail": 0, "hold": 720, "fee": 0.0025, "slip": 0.003, "fund": True},
    "TA": {"side": -1, "stop": 0.50, "tp": 0.15, "trail": 0, "hold": 720, "fee": 0.0025, "slip": 0.003, "fund": True},   # NF-2 / TA2 (12.12.2026): лише папір, рішення користувача 12.12.2026 00:29
    "HL": {"side": 1, "stop": 0.50, "tp": 1.00, "trail": 0, "hold": 336, "fee": 0.0025, "slip": 0.003, "fund": True},     # HOLD2-S L19 (18.12.2026): лише папір, рішення користувача 18.12.2026 10:44 («все вмикаємо»)
    "HS": {"side": -1, "stop": 0.50, "tp": 0.30, "trail": 0, "hold": 720, "fee": 0.0025, "slip": 0.003, "fund": True},    # HOLD2-S S2 (18.12.2026): лише папір; тейк 30% з 29.12.2026 (HSX: +36% грошей за тієї самої просадки; до того без тейка); сигнали підуть, коли в стрічці з'явиться зміна за 30 діб (~11.01.2027)
}


def asset_of(sym):
    """Монета без USDT і множника: 1000PEPEUSDT -> PEPE."""
    b = sym[:-4] if sym.endswith("USDT") else sym
    for pre in ("1000000", "10000", "1000", "1M"):
        if b.startswith(pre) and len(b) > len(pre):
            return b[len(pre):]
    return b


def monitoring(st):
    """Монети з позначкою Binance Monitoring (підвищений ризик делістингу), оновлення раз на 6 год.
    Повертає множину або None, якщо списку немає вже понад 24 год (тоді лонг L1 не входить). Без ключа (dry) — порожня множина."""
    m = st.setdefault("mon", {"t": 0, "assets": []}); key = E("BINANCE_KEY")
    if not key:
        return set()
    if now() - m["t"] > 6 * 3600_000:
        try:
            rows = Api(SPOT_URL, key).pub("/sapi/v1/spot/asset/tags")
            m["assets"] = sorted({str(r["assetCode"]).upper() for r in rows if any("monitor" in str(t).lower() for t in r.get("tags") or [])}); m["t"] = now()
        except Exception as e:  # noqa: BLE001
            log("monitoring tags:", e)
    return set(m["assets"]) if now() - m["t"] <= 24 * 3600_000 else None


def liq_ratio(k, oi):
    """Оцінена з OI теплова карта (як research/liq_run.py): нові позиції за 168 год розкладено на плечі 10/25/50;
    рівні, через які ціна вже пройшла, відкинуто. Повертає (шорт-ліквідації в межах +10%, лонг-ліквідації в межах −10%, відношення)."""
    H = 3600_000; o = {}
    for x in oi:                                                        # знімок на кінець години -> індекс цієї години
        o[int(x["timestamp"]) // H - 1] = float(x["sumOpenInterest"])
    hrs = [int(x[0]) // H for x in k]; c = [float(x[4]) for x in k]; h = [float(x[2]) for x in k]; lo = [float(x[3]) for x in k]
    i = len(k) - 1; up = dn = 0.0; mh, ml = float("-inf"), float("inf")
    for lag in range(1, 169):
        j = i - lag
        if j < 1:
            break
        mh, ml = max(mh, h[j + 1]), min(ml, lo[j + 1])
        a, b = o.get(hrs[j]), o.get(hrs[j] - 1)
        if a is None or b is None or a <= b:
            continue
        dd = (a - b) * c[j] / 3
        for lv in (10, 25, 50):
            sl, gl = c[j] * (1 + 0.9 / lv), c[j] * (1 - 0.9 / lv)
            if mh < sl <= c[i] * 1.10:
                up += dd
            if ml > gl >= c[i] * 0.90:
                dn += dd
    return up, dn, up / (dn + 1e-9)


def map_text(api, sym, out=None):
    """Команда /map МОНЕТА (прохання користувача 13.12.2026): живий стан монети й оцінка зон ліквідацій. Та сама модель, що liq_ratio
    (нові позиції за 168 год розкладено на плечі 10/25/50, пройдені рівні відкинуто), але по смугах відстані. Лише читає дані, нічого не торгує."""
    s = "".join(ch for ch in str(sym).upper() if ch.isalnum())
    if not s:
        return "Напиши монету: /map SYN"
    s = s if s.endswith(("USDT", "USDC")) else s + "USDT"; H = 3600_000
    try:
        k = api.pub("/fapi/v1/klines", symbol=s, interval="1h", limit=200); oi = api.pub("/futures/data/openInterestHist", symbol=s, period="1h", limit=200)
    except Exception as e:  # noqa: BLE001
        return "🗺 %s: даних немає (%s). Перевір назву монети на ф'ючерсах Binance." % (s, str(e)[:80])
    if not k or len(k) < 30 or not oi:
        return "🗺 %s: замало даних (монета нова або такої немає на ф'ючерсах Binance)." % s
    o = {int(x["timestamp"]) // H - 1: float(x["sumOpenInterest"]) for x in oi}
    hrs = [int(x[0]) // H for x in k]; c = [float(x[4]) for x in k]; h = [float(x[2]) for x in k]; lo = [float(x[3]) for x in k]; i = len(k) - 1; px = c[i]
    up, dn = [], []; mh, ml = float("-inf"), float("inf")
    for lag in range(1, 169):
        j = i - lag
        if j < 1:
            break
        mh, ml = max(mh, h[j + 1]), min(ml, lo[j + 1]); a, b = o.get(hrs[j]), o.get(hrs[j] - 1)
        if a is None or b is None or a <= b:
            continue
        dd = (a - b) * c[j] / 3
        for lv in (10, 25, 50):
            sl, gl = c[j] * (1 + 0.9 / lv), c[j] * (1 - 0.9 / lv)
            if sl > mh and sl > px:
                up.append((sl / px - 1, dd))
            if gl < ml and gl < px:
                dn.append((1 - gl / px, dd))
    m = lambda v: ("$%.2f млн" % (v / 1e6)) if v >= 1e5 else ("$%.0f тис." % (v / 1e3))
    fmt = lambda v: "%.6g" % v
    def bands(lv, sign):
        out = []
        for a, b in ((0, .05), (.05, .10), (.10, .20), (.20, 9)):
            v = sum(d for x, d in lv if a <= x < b)
            out.append("%s %s" % (("до %s5%%" % sign) if a == 0 else ("%s%d…%d%%" % (sign, a * 100, b * 100)) if b < 9 else ("далі %s20%%" % sign), m(v) if v else "немає"))
        return " | ".join(out)
    def peak(lv, sign):
        if not lv:
            return "немає"
        bins = {}
        for x, d in lv:
            bins[int(x * 100)] = bins.get(int(x * 100), 0) + d
        b = max(bins, key=bins.get); mid = (b + 0.5) / 100
        return "%s (%s%.0f%%, %s)" % (fmt(px * (1 + mid if sign == "+" else 1 - mid)), sign if sign == "+" else "−", mid * 100, m(bins[b]))
    u10 = sum(d for x, d in up if x <= .10); d10 = sum(d for x, d in dn if x <= .10)
    L = ["🗺 %s: ціна %s (за добу %+.1f%%)." % (s, fmt(px), (px / c[i - 24] - 1) * 100 if i >= 24 and c[i - 24] > 0 else 0)]
    try:
        soi = float(oi[-1].get("sumOpenInterest") or 0); sup = float(oi[-1].get("CMCCirculatingSupply") or 0); x = "OI %s" % m(soi * px)
        if out is not None:
            out.update(s=s, px=px, oi=soi, sup=sup, r24=(px / c[i - 24] - 1) if i >= 24 and c[i - 24] > 0 else 0.0,
                       oi7=(soi / float(oi[-169]["sumOpenInterest"]) - 1) if len(oi) >= 169 and float(oi[-169]["sumOpenInterest"]) > 0 else None)
        L.append(x + ((", OI/кап %.2f" % (soi / sup)) if sup > 0 else "") + ("; за 7 діб %+.0f%%." % ((soi / float(oi[-169]["sumOpenInterest"]) - 1) * 100) if len(oi) >= 169 and float(oi[-169]["sumOpenInterest"]) > 0 else "."))
    except Exception:  # noqa: BLE001
        pass
    for lab, path, key in (("Рахунки лонг/шорт", "/futures/data/globalLongShortAccountRatio", "longShortRatio"), ("позиції топ-трейдерів", "/futures/data/topLongShortPositionRatio", "longShortRatio")):
        try:
            v = float(api.pub(path, symbol=s, period="5m", limit=1)[-1][key]); L.append("%s %.2f." % (lab, v))
            if out is not None:
                out["crowd" if "global" in path else "top"] = v
        except Exception:  # noqa: BLE001
            pass
    try:
        L.append("Фандинг %+.3f%%." % (float(api.pub("/fapi/v1/premiumIndex", symbol=s)["lastFundingRate"]) * 100))
    except Exception:  # noqa: BLE001
        pass
    head = L[0] + " " + " ".join(x[0].upper() + x[1:] if n == 0 else x for n, x in enumerate(L[1:]))
    return "\n".join([head, "Оцінка зон ліквідацій (модель з росту OI за 7 діб, плечі 10 / 25 / 50; це не точні рівні):",
                      "ШОРТИ вище ціни: " + bands(up, "+"), "ЛОНГИ нижче ціни: " + bands(dn, "−"),
                      "Найбільше скупчення: шорти біля %s; лонги біля %s." % (peak(up, "+"), peak(dn, "−")),
                      "У межах ±10%%: шортів %s, лонгів %s, відношення шортів до лонгів %.2f (L1 бере понад %.2f)." % (m(u10) if u10 else "немає ($0)", m(d10) if d10 else "немає ($0)", u10 / (d10 + 1e-9) if d10 else 0, L1["liq"])])


MHIST_URL = "https://data.binance.vision/data/futures/um/daily/metrics/%s/%s-metrics-%s.zip"
MHIST_T = {}


def mhist_fetch(url):
    """Файл архіву Binance; None, якщо такого дня немає (404)."""
    for k in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 altbot"}), timeout=40) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            time.sleep(1 + k)
        except Exception:  # noqa: BLE001
            time.sleep(1 + k)
    raise RuntimeError("архів недоступний")


def mhist_day(raw):
    """zip одного дня → погодинні рядки [година від епохи, ціна, OI в монетах, рахунки лонг/шорт, позиції топ-трейдерів]."""
    import csv, io, zipfile
    z = zipfile.ZipFile(io.BytesIO(raw)); out = []
    for r in csv.DictReader(io.TextIOWrapper(z.open(z.namelist()[0]), "utf-8")):
        ts = r.get("create_time") or ""
        if ts[14:16] != "00":
            continue
        try:
            q = float(r["sum_open_interest"]); v = float(r["sum_open_interest_value"])
            if q <= 0 or v <= 0:
                continue
            f = lambda k: float(r[k]) if r.get(k) not in (None, "") else None
            out.append([calendar.timegm(time.strptime(ts[:13], "%Y-%m-%d %H")) // 3600, v / q, q, f("count_long_short_ratio"), f("sum_toptrader_long_short_ratio")])
        except Exception:  # noqa: BLE001
            continue
    return out


def mhist_load(sym, days=365, fetch=None, clock=None):
    """Погодинна історія монети з відкритого архіву Binance (ціна, OI, відношення) за останні days діб. Кеш на диску: state/mhist/<SYM>.json;
    докачує лише дні, яких бракує. Лише читання публічних файлів."""
    fetch = fetch or mhist_fetch; t = (clock or time.time)(); d0 = int(t // 86400); path = os.path.join(SDIR, "mhist", sym + ".json")
    try:
        cache = json.load(open(path))
    except Exception:  # noqa: BLE001
        cache = {"days": {}, "miss": {}}
    need = [d for d in range(d0 - days, d0) if str(d) not in cache["days"] and not (str(d) in cache["miss"] and (d < d0 - 3 or t - cache["miss"][str(d)] < 6 * 3600))]
    def one(d):
        try:
            raw = fetch(MHIST_URL % (sym, sym, time.strftime("%Y-%m-%d", time.gmtime(d * 86400))))
            return d, (mhist_day(raw) if raw else None)
        except Exception:  # noqa: BLE001
            return d, False
    if need:
        probe = one(need[-1])                                                        # спершу один найсвіжіший день: якщо архів недоступний — не смикати сотні файлів
        if probe[1] is False:
            raise RuntimeError("архів Binance недоступний")
        with ThreadPoolExecutor(8) as ex:
            for d, rows in [probe] + list(ex.map(one, need[:-1])):
                if rows:
                    cache["days"][str(d)] = rows
                elif rows is None or rows == []:
                    cache["miss"][str(d)] = t
        cache["days"] = {k: v for k, v in cache["days"].items() if int(k) >= d0 - days - 40}; cache["miss"] = {k: v for k, v in cache["miss"].items() if int(k) >= d0 - days - 40}
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True); json.dump(cache, open(path + ".tmp", "w")); os.replace(path + ".tmp", path)
        except Exception as e:  # noqa: BLE001
            log("mhist: кеш не записано:", repr(e)[:100])
    rows = sorted(r for k, v in cache["days"].items() if int(k) >= d0 - days for r in v)
    return rows


def analog_text(sym, rows, now, k=8, gap=72):
    """Схожі моменти ЦІЄЇ Ж монети в минулому (прохання користувача 15.12.2026): близькі OI, відношення рахунків, позиції топ-трейдерів,
    зміна ціни за добу й OI за 7 діб — і що було з ціною далі. rows: [година, ціна, OI, рахунки, топи]; now: стан із map_text. Опис, не сигнал."""
    import math, statistics
    if len(rows) < 24 * 30:
        return "📜 %s: історії в архіві замало (менше 30 діб) — схожі моменти не шукаю." % sym
    H = {r[0]: r for r in rows}; hs = [r[0] for r in rows]; hl = hs[-1]
    def chg(h, lag, col):
        a, b = H.get(h), H.get(h - lag)
        return (a[col] / b[col] - 1) if a and b and b[col] else None
    feats = []                                                                          # (година, [ln OI, ln рахунки, ln топи, зміна за добу, OI за 7 діб])
    for h in hs:
        r = H[h]
        feats.append((h, [math.log(r[2]) if r[2] else None, math.log(r[3]) if r[3] else None, math.log(r[4]) if r[4] else None, chg(h, 24, 1), chg(h, 168, 2)]))
    cur = [math.log(now["oi"]) if now.get("oi") else None, math.log(now["crowd"]) if now.get("crowd") else None, math.log(now["top"]) if now.get("top") else None, now.get("r24"), now.get("oi7")]
    use = [j for j in range(5) if cur[j] is not None]; sc = {}
    for j in use:
        v = [f[1][j] for f in feats if f[1][j] is not None]
        sc[j] = (statistics.pstdev(v) if len(v) > 50 else 0) or None
    use = [j for j in use if sc[j]]
    if len(use) < 3:
        return "📜 %s: бракує даних для порівняння (OI або відношень)." % sym
    cand = []
    for h, f in feats:
        if h > hl - 72 or any(f[j] is None for j in use):
            continue
        cand.append((math.sqrt(sum(((f[j] - cur[j]) / sc[j]) ** 2 for j in use) / len(use)), h))
    cand.sort(); pick = []
    for dist, h in cand:
        if dist > 0.75:
            break
        if all(abs(h - x[1]) >= gap for x in pick):
            pick.append((dist, h))
        if len(pick) >= k:
            break
    def fwd(h, n):
        a, b = H.get(h), H.get(h + n)
        return (b[1] / a[1] - 1) if a and b else None
    def path(h, n=168):
        p = [H[x][1] / H[h][1] - 1 for x in range(h + 1, h + n + 1) if x in H]
        return (max(p), min(p)) if len(p) >= n * 0.8 else (None, None)
    def first(h, x=0.10, n=168):
        for y in range(h + 1, h + n + 1):
            if y in H:
                r = H[y][1] / H[h][1] - 1
                if r >= x:
                    return 1
                if r <= -x:
                    return -1
        return 0
    pc = lambda v: ("%+.0f%%" % (v * 100)) if v is not None else "—"
    base = [fwd(h, 168) for h in hs[::24]]; base = [x for x in base if x is not None]
    n = len(pick); word = "момент" if n % 10 == 1 and n % 100 != 11 else "моменти" if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else "моментів"
    head = "📜 %s — що було з ціною, коли монета вже виглядала як зараз (схожі OI, лонги/шорти і рух за добу; історія за %d діб)" % (sym, (hl - hs[0]) // 24 + 1)
    if n < 3:
        return head + ":\nсхожих моментів майже немає (%d) — у такому стані монета ще не була, історія тут не підкаже." % n
    L = [head + ".", "Знайшов %d %s. Далі ціна пішла так:" % (n, word)]; r7 = []; fs = []
    for dist, h in sorted(pick, key=lambda x: x[1]):
        r = H[h]; mx, mn = path(h); x7 = fwd(h, 168); fs.append(first(h))
        if x7 is not None:
            r7.append(x7)
        L.append("• %s (ціна %s): через день %s, через 3 дні %s, через тиждень %s%s" % (
            time.strftime("%d.%m.%y", time.gmtime(h * 3600)), "%.4g" % r[1], pc(fwd(h, 24)), pc(fwd(h, 72)), pc(x7),
            ("; за тиждень найвище %s, найнижче %s" % (pc(mx), pc(mn))) if mx is not None else ""))
    if r7:
        up = sum(1 for x in r7 if x > 0)
        L.append("Разом: через тиждень ціна була вище в %d випадках із %d, типово %s. Першим був рух на +10%% — у %d, на −10%% — у %d." % (
            up, len(r7), pc(statistics.median(r7)), sum(1 for x in fs if x > 0), sum(1 for x in fs if x < 0)))
    if base:
        L.append("Звичайний тиждень цієї монети (без жодних умов): вище у %.0f%% випадків, типово %s." % (sum(1 for x in base if x > 0) / len(base) * 100, pc(statistics.median(base))))
    L.append("Випадків мало (%d) — це довідка, не сигнал." % n if n < 6 else "Це %d випадків однієї монети — довідка, не сигнал." % n)
    return "\n".join(L)


def analog_job(sym, now, send):
    """Фон для /map: докачати історію з архіву й надіслати схожі моменти окремим повідомленням."""
    try:
        send(analog_text(sym, mhist_load(sym), now))
    except Exception as e:  # noqa: BLE001
        log("analog:", sym, repr(e)[:160]); send("📜 %s: історію з архіву зараз не вдалося отримати (%s)." % (sym, str(e)[:60]))
    finally:
        MHIST_T.pop(sym, None)


BORROW_T = [None]


def borrow_pack(rows):
    """[(день, ставка)] → лише зміни ставки: [[день, ставка], ...] і останній день із даними."""
    d = dict(rows); days = sorted(d); out = []
    for x in days:
        if not out or out[-1][1] != d[x]:
            out.append([x, d[x]])
    return {"ch": out, "last": days[-1], "n": len(days)} if days else None


def borrow_hist_job(tg, assets, api, push, t_from=None, pause=0.25):
    """Разовий збір на прохання користувача (13.12.2026): історія денних ставок маржинальної позики Binance (крос-маржа) по монетах шортів.
    Лише читає (/sapi/v1/margin/interestRateHistory), нічого не позичає й не торгує. Результат — у гілку bot-log: data/borrow_hist.json."""
    D = 86400_000; t_end = now(); t0 = t_from or int(time.mktime((2023, 11, 1, 0, 0, 0, 0, 0, 0)) * 1000); out = {}; err = 0; msg = ""; calls = 0
    for n, a in enumerate(assets):
        rows = []; t = t0
        while t < t_end:
            t1 = min(t + 30 * D, t_end)
            try:
                r = api.get("/sapi/v1/margin/interestRateHistory", asset=a, startTime=t, endTime=t1); calls += 1
                rows += [(int(x["timestamp"]) // D, float(x["dailyInterestRate"])) for x in (r or [])]
            except ApiError as e:
                err += 1; msg = msg or str(e)[:160]
                if e.code in (-2015, -2014, -1022, 401, 403) or (err >= 30 and not out):
                    tg("⚠️ Історія ставок позики: зупинено, Binance відмовив (%s). Нічого не змінено." % msg); return
            except Exception as e:  # noqa: BLE001
                err += 1; msg = msg or repr(e)[:160]
            t = t1; time.sleep(pause)
        pk = borrow_pack(rows)
        if pk:
            out[a] = pk
        if (n + 1) % 100 == 0:
            push({"data/borrow_hist.json": json.dumps({"t": now(), "done": n + 1, "of": len(assets), "rates": out}, separators=(",", ":"))})
    push({"data/borrow_hist.json": json.dumps({"t": now(), "done": len(assets), "of": len(assets), "rates": out}, separators=(",", ":"))})
    tg("📚 Історія ставок позики зібрана: дані є по %d із %d монет, запитів %d, помилок %d%s. Файл у журналі, Claude його бачить." % (len(out), len(assets), calls, err, (" (%s)" % msg) if msg else ""))


def l1_om(api, s):
    """OI / монет в обігу зараз (ті самі поля, що в l1_scan). None — даних немає."""
    try:
        oi = api.pub("/futures/data/openInterestHist", symbol=s, period="1h", limit=2)
        soi = float(oi[-1].get("sumOpenInterest") or 0); sup = float(oi[-1].get("CMCCirculatingSupply") or 0)
        return soi / sup if sup > 0 and soi > 0 else None
    except Exception:  # noqa: BLE001
        return None


def l1_scan(api, syms, dk, tick, info):
    """Сигнали лонгу L1 у список L1S (логіка та сама, що в research/omh_run.py і omb_run.py: годинні свічки, 90 днів)."""
    cand = []
    for s in syms:
        d = dk.get(s) or []
        if s in L1_EXCL or info[s].get("delist") or len(d) < 63:
            continue
        px = float(tick[s]["lastPrice"]); lo = min(float(x[3]) for x in d)
        if lo > 0 and px / lo - 1 >= L1["lo90"] * 0.9:                    # грубий відбір за денними свічками, точна перевірка нижче
            cand.append(s)
    cand = sorted(cand, key=lambda s: -float(tick[s]["quoteVolume"]))[:40]

    def detail(s):
        try:
            k2 = api.pub("/fapi/v1/klines", symbol=s, interval="1h", limit=1500)
            k1 = api.pub("/fapi/v1/klines", symbol=s, interval="1h", endTime=int(k2[0][0]) - 1, limit=1500) if k2 else []
            return s, (k1 + k2, api.pub("/futures/data/openInterestHist", symbol=s, period="1h", limit=200))
        except Exception:  # noqa: BLE001
            return s, None
    out = []
    with ThreadPoolExecutor(6) as ex:
        for s, v in ex.map(detail, cand):
            if not v:
                continue
            k, oi = v
            k = [x for x in k if int(x[6]) < now()]                           # лише закриті години
            if len(k) < 1500 or not oi:
                continue
            c = [float(x[4]) for x in k]; lows = [float(x[3]) for x in k]; n = len(c)
            lo90 = min(lows[-2160:]); lo90r = c[-1] / lo90 - 1 if lo90 > 0 else 0.0
            hi = n - 1 - 168                                                    # ріст за 72 год у попередні 90 днів, без останнього тижня
            r72 = [c[j] / c[j - 72] - 1 for j in range(max(72, hi - 1991), hi + 1) if c[j - 72] > 0]
            if len(r72) < 1300:
                continue
            mp = max(r72)
            soi = float(oi[-1].get("sumOpenInterest") or 0); sup = float(oi[-1].get("CMCCirculatingSupply") or 0)
            om = soi / sup if sup > 0 else 0.0                                  # OI / монет в обігу = OI $ / капіталізація
            if lo90r >= L1["lo90"] and mp <= L1["pump"] and L1["om"] <= om <= 5:       # OI > 5 капіталізацій — зламані дані про монети в обігу (на історії: акції AXTI, SOXS, MRNA)
                lu, ld, lr = liq_ratio(k[-200:], oi)
                if lr > L1["liq"]:
                    bk = book(api, s, float(tick[s]["quoteVolume"]))                  # стакан — лише в журнал (на історії ознака непевна, 10.12.2026)
                    dep = (bk["a2"] + bk["b2"]) / (soi * c[-1]) if bk.get("a2") is not None and soi > 0 else None
                    try:                                                        # відстань від максимумів 180 / 365 днів — лише в журнал
                        dd = [float(x[2]) for x in api.pub("/fapi/v1/klines", symbol=s, interval="1d", limit=366)]
                        d180, d365 = c[-1] / max(dd[-180:]) - 1, c[-1] / max(dd) - 1
                    except Exception:  # noqa: BLE001
                        d180 = d365 = None
                    try:                                                        # лонг/шорт рахунків (натовп) — лише в журнал: на історії L1 кращий, коли натовп у шортах (11.12.2026, не фільтр)
                        crowd = round(float(api.pub("/futures/data/globalLongShortAccountRatio", symbol=s, period="5m", limit=1)[-1]["longShortRatio"]), 3)
                    except Exception:  # noqa: BLE001
                        crowd = None
                    out.append(dict(info[s], s=s, px=c[-1], om=round(om, 3), lo90r=round(lo90r, 3), mp=round(mp, 3), liq=round(min(lr, 99), 2), qv24=float(tick[s]["quoteVolume"]), crowd=crowd,
                                    imb2=bk.get("imb2"), dep2oi=round(dep, 4) if dep is not None else None,
                                    d180=round(d180, 3) if d180 is not None else None, d365=round(d365, 3) if d365 is not None else None,
                                    btc24=round(float(tick["BTCUSDT"]["priceChangePercent"]) / 100, 4) if "BTCUSDT" in tick else None))
    L1S[:] = out


def upbit_get(path, base="https://api.upbit.com"):
    try:
        with urllib.request.urlopen(urllib.request.Request(base + path, headers={"User-Agent": "Mozilla/5.0 altbot", "Accept": "application/json"}), timeout=10) as r:
            return json.loads(r.read())
    except Exception:  # noqa: BLE001
        return None


def bithumb_get(path):
    return upbit_get(path, "https://api.bithumb.com")


def bspot_get(path):
    return upbit_get(path, "https://api.binance.com")


def spot_starts(st, fetch=None):
    """Правило SL (папір): на споті Binance з'явилась пара USDT для монети, у якої ф'ючерс старший за добу → шорт через годину після першої спот-свічки.
    Перший виклик лише запам'ятовує наявні пари. Викликати ПІСЛЯ upbit_starts (той очищає UPB). Спот недоступний — тихо нічого не робить."""
    fetch = fetch or bspot_get; t = now()
    u = st.setdefault("paper", {"items": [], "seen": {}, "dl_init": False}).setdefault("bspot", {"known": None, "wait": {}})
    m = fetch("/api/v3/ticker/price")
    if not isinstance(m, list) or len(m) < 50:
        return
    usdt = sorted(str(x.get("symbol", ""))[:-4] for x in m if str(x.get("symbol", "")).endswith("USDT"))
    if u["known"] is None:
        u["known"] = usdt; return
    for tk in usdt:
        if tk not in u["known"]:
            u["known"].append(tk); u["wait"][tk] = t
    for tk, t_seen in list(u["wait"].items()):
        if t - t_seen > 7 * 86400_000:
            u["wait"].pop(tk); continue
        c = fetch("/api/v3/klines?symbol=%sUSDT&interval=1m&startTime=0&limit=1" % tk)      # найперша хвилинна свічка пари
        if not isinstance(c, list) or not c:
            continue                                                  # пара є, торгів ще немає — чекаємо
        try:
            t0 = int(c[0][0])
        except Exception:  # noqa: BLE001
            continue
        late = (t - t0) / 60000
        if late < 60:
            continue                                                  # вхід не раніше ніж через годину після старту
        u["wait"].pop(tk)
        sym = next((x for x in (tk + "USDT", "1000" + tk + "USDT", "1000000" + tk + "USDT") if x in ALLF and ALLF[x][1] < t0 - 86400_000), None)
        log("binance spot: старт торгів %sUSDT, %d хв тому; ф'ючерс: %s" % (tk, late, sym or "немає або молодший за добу"))
        if sym and late <= 300:
            UPB.append((sym, ALLF[sym][0], round(late), "SL"))


def upbit_starts(st, fetch=None, fetch_bh=None):
    """Корейські біржі Upbit (правило UP) і Bithumb (правило BH): нові пари KRW → UPB. Якщо біржа недоступна — тихо нічого не робить."""
    UPB[:] = []
    kr_starts(st, "upbit", "UP", fetch or upbit_get)
    if fetch_bh or not fetch:
        kr_starts(st, "bithumb", "BH", fetch_bh or bithumb_get)


def kr_starts(st, key, rule, fetch):
    """Нові пари KRW, якими почали торгувати не раніше ніж 4 год тому (час першої хвилинної свічки) і які мають ф'ючерс на Binance старший за добу → UPB.
    Перший виклик лише запам'ятовує наявні пари."""
    u = st.setdefault("paper", {"items": [], "seen": {}, "dl_init": False}).setdefault(key, {"known": None, "wait": {}}); t = now()
    m = fetch("/v1/market/all")
    if not isinstance(m, list) or len(m) < 50:
        return
    krw = sorted(x["market"][4:] for x in m if str(x.get("market", "")).startswith("KRW-"))
    if u["known"] is None:
        u["known"] = krw; return
    for tk in krw:
        if tk not in u["known"]:
            u["known"].append(tk); u["wait"][tk] = t
    for tk, t_seen in list(u["wait"].items()):
        if t - t_seen > 7 * 86400_000:
            u["wait"].pop(tk); continue
        c = fetch("/v1/candles/minutes/1?market=KRW-%s&count=200" % tk)
        if not isinstance(c, list) or not c:
            continue                                                  # пара в списку, але торгів ще немає — чекаємо
        try:
            t0 = min(calendar.timegm(time.strptime(x["candle_date_time_utc"][:19], "%Y-%m-%dT%H:%M:%S")) for x in c) * 1000
        except Exception:  # noqa: BLE001
            continue
        u["wait"].pop(tk); late = (t - t0) / 60000
        sym = next((x for x in (tk + "USDT", "1000" + tk + "USDT", "1000000" + tk + "USDT") if x in ALLF and ALLF[x][1] < t0 - 86400_000), None)
        log("%s: старт торгів KRW-%s, %d хв тому; ф'ючерс: %s" % (key, tk, late, sym or "немає або молодший за добу"))
        if sym and len(c) < 200 and late <= 240:                      # 200 хвилинних свічок = перша хвилина торгів уже за межами відповіді, старт невідомий
            UPB.append((sym, ALLF[sym][0], round(late), rule))


def paper_signals(st):
    """Нові паперові заявки зі скану. Одна монета — не частіше ніж раз на 72 год на правило."""
    pp = st.setdefault("paper", {"items": [], "seen": {}, "dl_init": False}); t = now(); new = []
    def add(rule, s, **kw):
        key = rule + ":" + s
        if t - pp["seen"].get(key, 0) < 72 * 3600_000 or any(x["s"] == s and x["rule"] == rule for x in pp["items"]):
            return
        pp["seen"][key] = t; it = dict(rule=rule, s=s, t_sig=t, t_last=t, **kw); pp["items"].append(it); new.append(it)
    for s, px, dd in DELIST:
        if dd > t + 3600_000:
            if "DL:" + s not in pp["seen"]:
                add("DL", s, state="open", entry=px, t_open=t, peak=px, end=dd, late=not pp["dl_init"])
    pp["dl_init"] = True
    for s, px, ob in NEWL:
        if 24 * 3600_000 <= t - ob < 30 * 3600_000:
            add("NL", s, state="open", entry=px, t_open=t, peak=px)
    for s, px, late, rule in UPB:
        add(rule, s, state="open", entry=px, t_open=t, peak=px, sig={{"SL": "spot_late_min", "UN": "unlock_pct"}.get(rule, "upbit_late_min"): late})
    for w in WATCH:
        if w.get("delist") or not w.get("serial"):
            continue
        sig = {k: w.get(k) for k in ("kind", "oi72", "from_lo", "rng3", "nospot", "f", "a5v", "b5v", "serial")}
        add("SD", w["s"], state="wait", level=w["px"] * 0.95, px_sig=w["px"], sig=sig)
        if w.get("hi72") and w["hi72"] * 1.01 > w["px"]:
            add("SB", w["s"], state="wait", level=w["hi72"] * 1.01, px_sig=w["px"], sig=sig)
    return new


def paper_step(it, candles, t_now):
    """Проганяє закриті годинні свічки [(t_open, high, low, close)] через заявку/позицію. Повертає запис про закриття або None."""
    R = PAPER_RULES[it["rule"]]; sd = R["side"]
    def done(px, reason, t):
        it["state"] = "closed"
        rec = {"rule": it["rule"], "s": it["s"], "t_sig": it["t_sig"], "t_open": it["t_open"], "t_close": t, "entry": it["entry"], "exit": px,
               "pnl_pct": round((sd * (px / it["entry"] - 1) - R["fee"] - (R.get("slip", 0) if reason == "стоп" else 0)) * 100, 2), "reason": reason, "late": it.get("late"), "sig": it.get("sig")}
        if it.get("hi") and it.get("lo"):                              # найбільший рух за і проти позиції, % від входу (щоб потім оцінити інші стопи й тейки)
            up, dn = (it["hi"] / it["entry"] - 1) * 100, (it["lo"] / it["entry"] - 1) * 100
            rec["best_pct"], rec["worst_pct"] = (round(up, 1), round(dn, 1)) if sd > 0 else (round(-dn, 1), round(-up, 1))
        return rec
    for t, h, l, c in candles:
        it["t_last"] = t + 3600_000 - 1; it["last_px"] = c
        if it["state"] == "wait":
            if t - it["t_sig"] > 24 * 3600_000:
                it["state"] = "expired"; return None
            hit = l <= it["level"] if it["rule"] == "SD" else h >= it["level"]
            if not hit:
                continue
            it.update(state="open", entry=it["level"], t_open=t, peak=it["level"]); continue      # вхід; супровід — з наступної свічки
        e = it["entry"]; it["hi"] = max(it.get("hi") or e, h); it["lo"] = min(it.get("lo") or e, l)
        if sd > 0:
            if l <= e * (1 - R["stop"]):
                return done(e * (1 - R["stop"]), "стоп", t)
            if R.get("tp") and h >= e * (1 + R["tp"]):
                return done(e * (1 + R["tp"]), "тейк", t)
            if R["trail"] and it["peak"] >= e * 1.15 and l <= it["peak"] * (1 - R["trail"]):
                return done(it["peak"] * (1 - R["trail"]), "трейлінг", t)
            it["peak"] = max(it["peak"], h)
        elif h >= e * (1 + R["stop"]):
            return done(e * (1 + R["stop"]), "стоп", t)
        elif R.get("tp") and l <= e * (1 - R["tp"]):
            return done(e * (1 - R["tp"]), "тейк", t)
        if (t - it["t_open"]) >= R["hold"] * 3600_000:
            return done(c, "час", t)
    if it["state"] == "open" and it.get("end") and t_now >= it["end"] - 3600_000 and it.get("last_px"):
        return done(it["last_px"], "кінець торгів", t_now)
    return None


def paper_run(api, st, tg):
    """Раз на годину після скану: нові заявки + супровід. Помилки тут не зачіпають живу торгівлю."""
    try:
        upbit_starts(st); spot_starts(st); unl_starts(); new = paper_signals(st); pp = st["paper"]; t = now()
        for it in list(pp["items"]):
            if it["rule"] in N3_RULES:                                 # правила N3 веде фоновий потік n3_job
                continue
            if it["state"] in ("wait", "open"):
                try:
                    k = api.pub("/fapi/v1/klines", symbol=it["s"], interval="1h", startTime=it["t_last"] + 1, limit=200)
                except Exception:  # noqa: BLE001
                    k = []
                rec = paper_step(it, [(int(x[0]), float(x[2]), float(x[3]), float(x[4])) for x in k if int(x[6]) < t], t)
                if rec and it["rule"] in ("SL", "UN"):                         # тижневий шорт: фандинг помітний (на історії близько −3% за 7 діб) — додаємо до результату
                    try:
                        fr = api.pub("/fapi/v1/fundingRate", symbol=it["s"], startTime=rec["t_open"], endTime=rec["t_close"], limit=1000)
                        rec["fund_pct"] = round(sum(float(x["fundingRate"]) for x in fr) * 100, 2); rec["pnl_pct"] = round(rec["pnl_pct"] + rec["fund_pct"], 2)
                    except Exception:  # noqa: BLE001
                        rec["fund_pct"] = None
                if rec:
                    with open(PAPER, "a") as f:
                        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    tg("📝 Папір %s %s закрито: %+.1f%% (%s)" % (rec["rule"], rec["s"], rec["pnl_pct"], rec["reason"]))
            if it["state"] in ("closed", "expired"):
                pp["items"].remove(it)
        names = {"DL": "шорт після делістингу", "SD": "лонг лімітка -5%", "SB": "лонг на пробій", "NL": "шорт нового лістингу (+24 год)", "UP": "шорт після старту торгів на Upbit", "SL": "шорт після старту споту на Binance (+1 год)", "UN": "шорт за 7 діб до розблокування", "BH": "шорт після старту торгів на Bithumb"}
        for it in new:
            if it["state"] == "open":
                tg("📝 Папір (без грошей): %s %s по %s, стоп %d%%" % (names[it["rule"]], it["s"], it["entry"], PAPER_RULES[it["rule"]]["stop"] * 100))
            else:
                tg("📝 Папір (без грошей): %s %s, рівень входу %.6g, діє 24 год" % (names[it["rule"]], it["s"], it["level"]))
    except Exception as e:  # noqa: BLE001
        log("paper:", type(e).__name__, str(e)[:120])


# ---- N3: три паперові правила WS2 (CR, PS, LF). Лише публічні дані й записи на папері; жодних заявок на біржу.
def n3_pumps(c):
    """Скільки разів за попередні 90 днів (без останнього тижня) ріст за 72 год перетинав +50% знизу вгору (npump90 у дослідженні). None — замало історії."""
    hi = len(c) - 1 - 168; lo = max(hi - 1991, 0)
    if hi - lo + 1 < 1300:
        return None
    k = 0
    for j in range(max(lo, 73), hi + 1):
        if c[j - 72] > 0 and c[j - 73] > 0 and c[j] / c[j - 72] - 1 >= 0.5 and c[j - 1] / c[j - 73] - 1 < 0.5:
            k += 1
    return k


def n3_spot_net(s):
    """Чисті покупки тейкерів на споті Binance за останні 24 закриті години до обігу (snet24). None, якщо пари немає або даних мало."""
    try:
        with urllib.request.urlopen(urllib.request.Request("https://api.binance.com/api/v3/klines?symbol=%s&interval=1h&limit=25" % s, headers=UA), timeout=15) as r:
            k = json.loads(r.read().decode())
    except Exception:  # noqa: BLE001
        return None
    k = [x for x in k if int(x[6]) < now()][-24:]
    qv = sum(float(x[7]) for x in k)
    return sum(2 * float(x[10]) - float(x[7]) for x in k) / qv if len(k) >= 18 and qv > 0 else None


def fund24(api, h0):
    """Сума виплат фандингу за останні 24 год по всіх монетах кількома запитами (без symbol біржа віддає всі монети): {монета: %}."""
    lo = h0 - 24 * 3600_000 + 60_000; hi = h0 + 60_000; seen = set(); out = {}; start = lo
    for _ in range(12):
        fh = api.pub("/fapi/v1/fundingRate", startTime=start, endTime=hi, limit=1000); new = 0
        for x in fh:
            k = (x["symbol"], int(x["fundingTime"]))
            if k in seen or not lo <= k[1] < hi:
                continue
            seen.add(k); new += 1; out[k[0]] = out.get(k[0], 0.0) + float(x["fundingRate"]) * 100
        if len(fh) < 1000 or not new:
            break
        start = max(int(x["fundingTime"]) for x in fh)
    return out


def n3_scan(api, sc=None, spots=None, spot_net=None, pace=0.2, hold=None):
    """Сигнали CR / PS / LF за даними останнього скану: [(правило, монета, ціна, ознаки)]. Пороги — N3 (research/HYPOTHESES.md, N3)."""
    sc = SCAN if sc is None else sc; syms, tick, info, dk = sc.get("syms") or [], sc.get("tick") or {}, sc.get("info") or {}, sc.get("dk") or {}
    spot_net = spot_net or n3_spot_net; out = []; t = now(); h0 = t // 3600_000 * 3600_000; err = [0]
    ok = [s for s in syms if s in info and s in tick and not info[s].get("delist") and float(tick[s]["lastPrice"]) > 0]
    px = {s: float(tick[s]["lastPrice"]) for s in ok}

    def call(f, s):
        if err[0] >= 15:                                               # біржа відмовляє (ліміт запитів) — не наполягаємо
            return s, None
        try:
            time.sleep(pace); return s, f(s)
        except Exception:  # noqa: BLE001
            err[0] += 1; return s, None
    with ThreadPoolExecutor(4) as ex:
        oiusd = {s: v for s, v in ex.map(lambda s: call(lambda q: float(api.pub("/fapi/v1/openInterest", symbol=q)["openInterest"]) * px[q], s), ok) if v}
    # CR: натовп у лонгах на монеті з великим OI
    big = [s for s in ok if oiusd.get(s, 0) >= N3["cr_oi"]]
    with ThreadPoolExecutor(3) as ex:
        for s, v in ex.map(lambda s: call(lambda q: float(api.pub("/futures/data/globalLongShortAccountRatio", symbol=q, period="5m", limit=1)[-1]["longShortRatio"]), s), big):
            if v is not None and v >= N3["cr_crowd"]:
                out.append(("CR", s, px[s], {"crowd": round(v, 3), "oiusd": round(oiusd[s])}))
    # LF: малий OI + фандинг за 7 діб вищий за базовий + мала капіталізація
    def fund7(q):
        fh = api.pub("/fapi/v1/fundingRate", symbol=q, startTime=h0 - 169 * 3600_000, limit=1000)
        return sum(float(x["fundingRate"]) for x in fh if h0 - 168 * 3600_000 <= int(x["fundingTime"]) < h0) * 100
    small = [s for s in ok if 0 < oiusd.get(s, 0) <= N3["lf_oi"] and 0 < info[s].get("onboard", 0) < t - 5 * 86400_000]
    with ThreadPoolExecutor(3) as ex:
        hot = [(s, v) for s, v in ex.map(lambda s: call(fund7, s), small) if v is not None and v >= N3["lf_fund"]]
    for s, fs in hot:
        _, v = call(lambda q: api.pub("/futures/data/openInterestHist", symbol=q, period="5m", limit=1), s)
        sup = float(v[-1].get("CMCCirculatingSupply") or 0) if v else 0.0
        if 0 < sup * px[s] <= N3["lf_cap"]:
            out.append(("LF", s, px[s], {"oiusd": round(oiusd[s]), "cap": round(sup * px[s]), "fsum7": round(fs, 3), "dil90": (dilution() or {}).get(s), "float": (DIL.get("fl") or {}).get(s)}))
    # PS: серійний памп, який продають на споті, а топ-трейдери додають лонги
    spots = spot_set() if spots is None else spots

    def dtop(q):
        d = sorted(api.pub("/futures/data/topLongShortPositionRatio", symbol=q, period="5m", limit=289), key=lambda x: int(x["timestamp"]))
        if len(d) < 200 or not 23.5 * 3600_000 <= int(d[-1]["timestamp"]) - int(d[0]["timestamp"]) <= 24.5 * 3600_000:
            return None
        return float(d[-1]["longShortRatio"]) - float(d[0]["longShortRatio"])
    cand = []
    for s in ok:
        d = dk.get(s) or []
        if spots and s[:-4] in spots and len(d) >= 62 and min(float(x[3]) for x in d) > 0 and max(float(x[2]) for x in d) / min(float(x[3]) for x in d) >= 1.5:
            cand.append(s)
    with ThreadPoolExecutor(3) as ex:
        up = [(s, v) for s, v in ex.map(lambda s: call(dtop, s), cand) if v is not None and v >= N3["ps_dtop"]]
    for s, dv in up:
        sn = spot_net(s)
        if sn is None or sn > N3["ps_snet"]:
            continue

        def closes(q):
            k2 = api.pub("/fapi/v1/klines", symbol=q, interval="1h", limit=1500)
            k1 = api.pub("/fapi/v1/klines", symbol=q, interval="1h", endTime=int(k2[0][0]) - 1, limit=1500) if k2 else []
            return [float(x[4]) for x in k1 + k2 if int(x[6]) < t]
        _, c = call(closes, s); n = n3_pumps(c) if c else None
        if n is not None and n >= N3["ps_pumps"]:
            _, vv = call(lambda q: api.pub("/futures/data/openInterestHist", symbol=q, period="5m", limit=1), s)   # капіталізація — лише в журнал: на історії PS із кап. < $48 млн вибиває стопом утричі частіше (PSS, 11.12.2026)
            sup = float(vv[-1].get("CMCCirculatingSupply") or 0) if vv else 0.0
            out.append(("PS", s, px[s], {"dtop24": round(dv, 3), "snet24": round(sn, 4), "pumps": n, "oiusd": round(oiusd.get(s, 0)), "cap": round(sup * px[s]) if sup > 0 else None}))
    # TA: монета далеко над мінімумом 90 діб, а серед рахунків топ-трейдерів лонгів утричі більше, ніж шортів (лише папір)
    far = {}
    for s in ok:
        d = dk.get(s) or []; lows = [float(x[3]) for x in d]
        if len(d) >= 62 and min(lows) > 0 and px[s] / min(lows) - 1 >= N3["ta_lo"]:
            far[s] = px[s] / min(lows) - 1
    with ThreadPoolExecutor(3) as ex:
        for s, v in ex.map(lambda s: call(lambda q: float(api.pub("/futures/data/topLongShortAccountRatio", symbol=q, period="5m", limit=1)[-1]["longShortRatio"]), s), list(far)):
            if v is not None and v >= N3["ta_top"]:
                out.append(("TA", s, px[s], {"topacc": round(v, 3), "lo90": round(far[s], 3), "oiusd": round(oiusd.get(s, 0))}))
    # HL / HS: склад власників зі стрічки holdf.json (знімки CoinGecko) — лише папір (HOLD2-S, 18.12.2026)
    hf = holders() if hold is None else hold
    if hf:
        g, dw = hf.get("g") or {}, hf.get("dw") or {}
        low = [s for s in ok if g.get(s) and g[s][0] is not None and 0 < g[s][0] <= N3["hl_top1"] and 0 < info[s].get("onboard", 0) < t - N3["hl_age_d"] * 86400_000]
        _, f24 = call(lambda q: fund24(api, h0), None) if low else (None, None)
        for s in low:
            v = (f24 or {}).get(s)
            if v is not None and v >= N3["hl_fund"]:
                out.append(("HL", s, px[s], {"fsum24": round(v, 4), "top1": g[s][0], "cex": g[s][2] if len(g[s]) > 2 else None, "oiusd": round(oiusd.get(s, 0))}))
        grow = [s for s in ok if dw.get(s) is not None and dw[s] >= N3["hs_dw"]]
        with ThreadPoolExecutor(3) as ex:
            for s, v in ex.map(lambda s: call(lambda q: float(api.pub("/futures/data/topLongShortPositionRatio", symbol=q, period="5m", limit=1)[-1]["longShortRatio"]), s), grow):
                if v is not None and v >= N3["hs_toppos"]:
                    out.append(("HS", s, px[s], {"toppos": round(v, 3), "d_whale": dw[s], "top1": g[s][0] if g.get(s) else None, "oiusd": round(oiusd.get(s, 0))}))
    if err[0]:
        log("N3: помилок запитів %d%s" % (err[0], " — скан обірвано" if err[0] >= 15 else ""))
    return out


def n3_extra(api, s, px, oiusd):
    """Лише в журнал для нових сигналів CR (AUD-1, 11.12.2026): капіталізація, OI/кап, найбільший ріст за 72 год за 90 днів без останнього тижня (mp90),
    волатильність годинних змін за 7 діб (vol7). На історії CR кращий при mp90 >= 0.281, вищому OI/кап і вищій волатильності. Торгівлі не зачіпає."""
    out = {}
    try:
        v = api.pub("/futures/data/openInterestHist", symbol=s, period="5m", limit=1); sup = float(v[-1].get("CMCCirculatingSupply") or 0) if v else 0.0
        if sup > 0 and px > 0:
            out["cap"] = round(sup * px); out["om"] = round(oiusd / (sup * px), 4) if oiusd else None
    except Exception:  # noqa: BLE001
        pass
    try:
        k2 = api.pub("/fapi/v1/klines", symbol=s, interval="1h", limit=1500)
        k1 = api.pub("/fapi/v1/klines", symbol=s, interval="1h", endTime=int(k2[0][0]) - 1, limit=1500) if k2 else []
        c = [float(x[4]) for x in k1 + k2 if int(x[6]) < now()]; hi = len(c) - 1 - 168
        r72 = [c[j] / c[j - 72] - 1 for j in range(max(72, hi - 1991), hi + 1) if c[j - 72] > 0]
        if len(r72) >= 1300:
            out["mp90"] = round(max(r72), 3)
        d = [c[j] / c[j - 1] - 1 for j in range(len(c) - 168, len(c)) if j > 0 and c[j - 1] > 0]
        if len(d) >= 150:
            m = sum(d) / len(d); out["vol7"] = round((sum((x - m) ** 2 for x in d) / len(d)) ** 0.5, 4)
    except Exception:  # noqa: BLE001
        pass
    return out


def n3_add(st, sigs):
    """Нові паперові позиції N3: по монеті й правилу не частіше ніж раз на 7 діб і не поки така вже відкрита."""
    pp = st.setdefault("paper", {"items": [], "seen": {}, "dl_init": False}); t = now(); new = []
    for rule, s, px, sig in sigs:
        key = rule + ":" + s
        if t - pp["seen"].get(key, 0) < N3["cool_h"] * 3600_000 or any(x["s"] == s and x["rule"] == rule for x in pp["items"]):
            continue
        pp["seen"][key] = t; it = dict(rule=rule, s=s, t_sig=t, t_last=t, state="open", entry=px, t_open=t, peak=px, sig=sig); pp["items"].append(it); new.append(it)
    return new


def n3_stats():
    """Закриті паперові угоди N3 по правилах: {правило: (кількість, середнє з фандингом %, плюсових)}."""
    out = {}
    try:
        rows = [json.loads(x) for x in open(PAPER) if x.strip()]
    except Exception:  # noqa: BLE001
        rows = []
    for r in N3_RULES:
        v = [x.get("pnl_f_pct", x["pnl_pct"]) for x in rows if x.get("rule") == r]
        out[r] = (len(v), sum(v) / len(v) if v else 0.0, sum(1 for x in v if x > 0))
    return out


def n3_text(st):
    pp = st.get("paper") or {}; S = n3_stats(); lines = ["📝 Папір WS2 (без грошей)%s:" % ("" if N3["on"] else " — ВИМКНЕНО")]
    for r in N3_RULES:
        op = [x for x in pp.get("items", []) if x["rule"] == r and x["state"] == "open"]
        fl = [(PAPER_RULES[r]["side"] * (x["last_px"] / x["entry"] - 1)) * 100 for x in op if x.get("last_px")]
        n, m, w = S[r]
        lines.append("%s %s: відкрито %d%s; закрито %d%s" % (r, N3_NAMES[r], len(op), (" (зараз у середньому %+.1f%%)" % (sum(fl) / len(fl))) if fl else "",
                                                             n, (", у середньому %+.1f%% на угоду, плюсових %d" % (m, w)) if n else ""))
    return "\n".join(lines)


def n3_ps_text(it):
    """Повідомлення про новий паперовий шорт PS (прохання користувача 12.12.2026): одразу, з позначкою, після якого пампу угода."""
    g = it.get("sig") or {}; n = int(g.get("pumps") or 0)
    mark = "угода після третього пампу" if n == 3 else "угода після %d пампів" % n
    return "📝 Папір PS (без грошей): шорт %s по %s — %s (+50%% за 90 днів). Топ-трейдери за добу %+.2f, на споті продають %+.1f%%. Стоп 50%%, тейк 15%%, до 14 діб." % (
        it["s"], it["entry"], mark, g.get("dtop24") or 0, (g.get("snet24") or 0) * 100)


def n3_h_text(new):
    """Повідомлення про нові паперові HL / HS (прохання користувача 18.12.2026: «як у PS»). Понад три нових за раз — одним рядком на правило."""
    out = []
    for rule in ("HL", "HS"):
        its = [x for x in new if x["rule"] == rule]
        if len(its) > 3:
            out.append("📝 Папір %s (без грошей): нових %d — %s" % (rule, len(its), ", ".join(x["s"][:-4] for x in its))); continue
        for it in its:
            g = it.get("sig") or {}
            if rule == "HL":
                out.append("📝 Папір HL (без грошей): лонг %s по %s — фандинг за добу %+.3f%% (вище звичайного), найбільший гаманець %.1f%%. Стоп 50%%, тейк 100%%, до 14 діб." % (
                    it["s"], it["entry"], g.get("fsum24") or 0, (g.get("top1") or 0) * 100))
            else:
                out.append("📝 Папір HS (без грошей): шорт %s по %s — топ-трейдери лонг/шорт %.2f, великі гаманці без мітки за місяць %+.1f%% емісії. Стоп 50%%, без тейка, до 30 діб." % (
                    it["s"], it["entry"], g.get("toppos") or 0, (g.get("d_whale") or 0) * 100))
    return out


def n3_job(api, st, lock, tg, scan_fn=None, delay=60, live_fn=None, live_ps=None):
    """Фоновий потік після щогодинного скану: супровід паперових позицій N3, нові сигнали, раз на добу — підсумок у Telegram.
    Усі зміни стану — під замком бота. Помилки тут не зачіпають живу торгівлю. Починає через хвилину після скану і йде повільно,
    щоб не ділити з живим сканом ліміт запитів біржі."""
    try:
        time.sleep(delay)
        t = now(); pp = st.setdefault("paper", {"items": [], "seen": {}, "dl_init": False})
        for it in [x for x in list(pp["items"]) if x["rule"] in N3_RULES and x["state"] == "open"]:
            try:
                k = api.pub("/fapi/v1/klines", symbol=it["s"], interval="1h", startTime=it["t_last"] + 1, limit=200)
            except Exception:  # noqa: BLE001
                continue
            with lock:
                if it not in pp["items"] or it.get("state") != "open":     # інший потік n3_job уже закрив цю позицію (11.12.2026: EVAA записано двічі)
                    continue
                rec = paper_step(it, [(int(x[0]), float(x[2]), float(x[3]), float(x[4])) for x in k if int(x[6]) < t], t)
                if rec:
                    pp["items"].remove(it)                                 # одразу під замком, щоб паралельний потік не закрив удруге
            if rec:
                try:                                                       # фактичний фандинг за час угоди: лонг платить додатну ставку, шорт отримує
                    fh = api.pub("/fapi/v1/fundingRate", symbol=rec["s"], startTime=rec["t_open"], endTime=rec["t_close"] + 3600_000, limit=1000)
                    rec["fund_pct"] = round(-PAPER_RULES[rec["rule"]]["side"] * sum(float(x["fundingRate"]) for x in fh) * 100, 2); rec["pnl_f_pct"] = round(rec["pnl_pct"] + rec["fund_pct"], 2)
                except Exception:  # noqa: BLE001
                    pass
                with lock:
                    with open(PAPER, "a") as f:
                        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    if it in pp["items"]:
                        pp["items"].remove(it)
                    pp.setdefault("n3_closed", []).append("%s %s %+.1f%% (%s)" % (rec["rule"], rec["s"][:-4], rec.get("pnl_f_pct", rec["pnl_pct"]), rec["reason"]))
                    st["dirty"] = True
        sigs = (scan_fn or n3_scan)(api)
        with lock:                                                         # нові сигнали CR (не в паузі й не відкриті) — дописати ознаки в журнал
            fresh = [(q, px, sig) for rule, q, px, sig in sigs if rule == "CR" and isinstance(sig, dict) and now() - pp["seen"].get("CR:" + q, 0) >= N3["cool_h"] * 3600_000
                     and not any(x["s"] == q and x["rule"] == "CR" for x in pp["items"])]
        for q, px, sig in fresh[:8]:
            if api is not None:
                sig.update({k: v for k, v in n3_extra(api, q, px, sig.get("oiusd") or 0).items() if k not in sig})
        with lock:
            new = n3_add(st, sigs); ps_new = [n3_ps_text(it) for it in new if it["rule"] == "PS"] + n3_h_text(new)
            if new:
                sig_journal([dict(it["sig"], s=it["s"], px=it["entry"], tags=[it["rule"]], taken=True, paper=True) for it in new])
                pp.setdefault("n3_new", []).extend("%s %s" % (it["rule"], it["s"][:-4]) for it in new); st["dirty"] = True
            day = time.strftime("%Y-%m-%d", time.gmtime())
            if pp.get("n3_day") != day and time.gmtime().tm_hour >= 6 and (pp.get("n3_new") or pp.get("n3_closed")):     # підсумок раз на добу (після 08:00 за Києвом)
                msg = n3_text(st) + "\nЗа добу нових: %s\nЗакрито: %s" % (", ".join(pp.get("n3_new") or []) or "немає", ", ".join(pp.get("n3_closed") or []) or "немає")
                pp["n3_day"] = day; pp["n3_new"] = []; pp["n3_closed"] = []
            else:
                msg = None
            if live_fn:                                                    # живий LF (лише після /lf): ті самі сигнали, окремі ліміти
                try:
                    info = SCAN.get("info") or {}
                    gs = [dict(sig, s=q, px=px, tick=info[q]["tick"], step=info[q]["step"], min_notional=info[q].get("min_notional", 5.0)) for rule, q, px, sig in sigs if rule == "LF" and q in info]
                    live_fn(gs)
                    st["last_lf"] = [{k: g.get(k) for k in ("s", "px", "oiusd", "cap", "fsum7", "dil90", "taken", "skip")} for g in gs]
                    if any(g.get("taken") for g in gs):
                        sig_journal([dict(x, tags=["LF"]) for x in st["last_lf"] if x.get("taken")])
                except Exception as e:  # noqa: BLE001
                    log("LF наживо:", type(e).__name__, str(e)[:120])
            if live_ps:                                                    # живий PS (лише після /ps): ті самі сигнали, окремі ліміти
                try:
                    info = SCAN.get("info") or {}
                    gp = [dict(sig, s=q, px=px, tick=info[q]["tick"], step=info[q]["step"], min_notional=info[q].get("min_notional", 5.0)) for rule, q, px, sig in sigs if rule == "PS" and q in info]
                    live_ps(gp)
                    st["last_ps"] = [{k: g.get(k) for k in ("s", "px", "dtop24", "snet24", "pumps", "oiusd", "cap", "taken", "skip")} for g in gp]
                    if any(g.get("taken") for g in gp):
                        sig_journal([dict(x, tags=["PS"]) for x in st["last_ps"] if x.get("taken")])
                except Exception as e:  # noqa: BLE001
                    log("PS наживо:", type(e).__name__, str(e)[:120])
        if msg:
            tg(msg)
        for m in ps_new:
            tg(m)
        log("N3: сигналів %d, нових паперових %d" % (len(sigs), len(new)))
    except Exception as e:  # noqa: BLE001
        log("n3:", type(e).__name__, str(e)[:120])


class Bot:
    def __init__(self, api, broker, st, tg=None):
        self.api, self.b, self.st, self.tg = api, broker, st, tg or (lambda m: None)
        self.lock = threading.RLock()                       # основний цикл і потік SQ не змінюють стан одночасно
        for k, v in (("pending", []), ("open", []), ("closed_at", {}), ("paused", False), ("day", ""), ("day_pnl", 0.0), ("last_scan", 0), ("off", {})):
            st.setdefault(k, v)

    def save(self):
        with self.lock:
            for _ in range(5):
                try:
                    txt = json.dumps(self.st)
                    break
                except RuntimeError:                        # словник змінився під час запису (інший потік) — ще раз
                    time.sleep(0.05)
            else:
                return
            tmp = STATE + ".tmp"
            with open(tmp, "w") as f:
                f.write(txt)
            os.replace(tmp, STATE)

    # ---- нові входи
    def can_enter(self):
        d = time.strftime("%Y-%m-%d", time.gmtime())
        if self.st["day"] != d:
            self.st["day"], self.st["day_pnl"] = d, 0.0
        if self.st["paused"]:
            return "пауза (команда /stop)"
        if self.st["day_pnl"] <= -DAILY_LOSS:
            return "денний ліміт збитку"
        shorts = [x for x in self.st["pending"] + self.st["open"] if x.get("side") != "L" and not any(t in (x.get("tags") or []) for t in ("SQ", "PS"))]   # лонги L1 / LF і шорти SQ / PS мають окремі ліміти
        if len(shorts) >= MAX_POS:
            return "максимум позицій"
        used = sum(x["usd"] for x in shorts)
        if used + TRADE_USD > CAPITAL + 1e-9:
            return "ліміт капіталу"
        return None

    def on_signals(self, sigs, regime):
        self.st["regime"] = regime
        if not regime["shorts_on"]:
            for g in sigs:
                g["skip"] = "шорти вимкнено режимом"
            return
        busy = {x["s"] for x in self.st["pending"] + self.st["open"]}
        try:
            held = self.b.positions()
        except Exception as e:  # noqa: BLE001
            log("positions", e); return
        cfg = self.st.get("cfg") or {}
        for g in sigs:
            why = self.can_enter()
            if why:
                log("нових входів немає:", why); g["skip"] = why; break
            s = g["s"]
            if s in busy:
                g["skip"] = "уже в роботі"; continue
            if now() - self.st["closed_at"].get(s, 0) < COOL_H * 3600_000:
                g["skip"] = "перерва після угоди"; continue
            tags = [t for t in g["tags"] if not cfg.get("setups") or t in cfg["setups"]]
            if not tags:
                g["skip"] = "сетап не в правилах v2"; continue
            if cfg.get("max_oi") and (g.get("oiusd") or 0) >= cfg["max_oi"]:
                g["skip"] = "OI понад ліміт v2"; continue
            if all(self.st["off"].get(t) for t in tags):
                g["skip"] = "сетап вимкнено"; continue             # усі сетапи цього сигналу вимкнені
            price = rnd(g["px"] * (1 + LIM), g["tick"]); qty = rnd(TRADE_USD / float(price), g["step"])
            if float(qty) <= 0 or float(qty) * float(price) < g["min_notional"]:
                g["skip"] = "замала сума"; continue
            if s in held or s in EXCLUDE:
                g["skip"] = "позиція користувача"; continue        # на акаунті вже є позиція в цій монеті (твоя) — не чіпаємо
            try:
                self.b.prepare(s, self.st.get("lev") or LEV)             # плече шортів: /lev2 … /lev5 з Telegram або LEVERAGE із середовища
                oid = self.b.limit_sell(s, qty, price, "ab%d" % (now() % 10 ** 12))
            except Exception as e:  # noqa: BLE001
                log("вхід не поставлено", s, e); g["skip"] = "помилка заявки"; continue
            g["taken"] = True
            self.st["pending"].append({"s": s, "oid": oid, "qty": float(qty), "price": float(price), "usd": round(float(qty) * float(price), 2),
                                       "t_sig": now(), "tags": tags, "tick": g["tick"], "step": g["step"], "sig": dict(g)})
            busy.add(s); self.save()
            self.tg("🟡 Лімітка на шорт %s %s по %s ($%.0f), сетап %s" % (s, qty, price, float(qty) * float(price), "+".join(tags)))

    def on_lf(self, sigs):
        """Лонг LF наживо: вхід по ринку без плеча, одразу стоп 50% і тейк +100%. Лише після /lf; свої ліміти (LF_MAX позицій по LF_USD).
        Одна монета — одна позиція на всі стратегії: якщо монета вже в роботі (шорт, L1, лімітка) — пропуск."""
        st = self.st; last = st.setdefault("lf_last", {})
        busy = {x["s"] for x in st["pending"] + st["open"]}; held = None
        for g in sigs:
            s = g["s"]
            d = time.strftime("%Y-%m-%d", time.gmtime())
            if st["day"] != d:
                st["day"], st["day_pnl"] = d, 0.0
            why = ("лонг LF не ввімкнено (/lf)" if not st.get("lf_on") else "LF вимкнено умовою зупинки" if st["off"].get("LF") else "пауза (команда /stop)" if st["paused"]
                   else "денний ліміт збитку" if st["day_pnl"] <= -DAILY_LOSS else "максимум лонгів LF" if sum(1 for x in st["open"] if "LF" in (x.get("tags") or [])) >= LF["max"]
                   else "уже в роботі" if s in busy else "монета виключена" if s in EXCLUDE or s in L1_EXCL
                   else "перерва LF по монеті" if now() - last.get(s, 0) < LF["cool_h"] * 3600_000 else None)
            if not why and LF["dil90"] > 0:                                # фільтр розмивання: немає свіжого файла → не входимо; монети у файлі немає → входимо
                dl = dilution(); g["dil90"] = (dl or {}).get(s) if g.get("dil90") is None else g["dil90"]
                why = "немає даних про розмивання" if dl is None else ("розмивання за 90 діб %+.0f%%" % (g["dil90"] * 100)) if g["dil90"] is not None and g["dil90"] >= LF["dil90"] else None
            if why:
                g["skip"] = why; continue
            qty = rnd(LF["usd"] / g["px"], g["step"])
            if float(qty) <= 0 or float(qty) * g["px"] < g["min_notional"]:
                g["skip"] = "замала сума"; continue
            if held is None:
                try:
                    held = self.b.positions()
                except Exception as e:  # noqa: BLE001
                    log("positions", e); return
            if s in held:
                g["skip"] = "позиція користувача"; continue
            try:
                self.b.prepare(s, LF["lev"])
                avg, filled = self.b.market_buy(s, qty)
            except Exception as e:  # noqa: BLE001
                log("лонг LF не відкрито", s, e); g["skip"] = "помилка заявки"; continue
            if filled <= 0:
                g["skip"] = "не виконано"; continue
            entry = avg or g["px"]; last[s] = now(); g["taken"] = True; busy.add(s)
            p = {"s": s, "side": "L", "tags": ["LF"], "qty": filled, "entry": entry, "usd": round(filled * entry, 2), "t_sig": now(), "t_open": now(),
                 "tick": g["tick"], "step": g["step"], "hold_h": LF["hold_h"], "stop_pct": LF["stop"], "tp_pct": LF["tp"],
                 "sig": {k: g.get(k) for k in ("px", "oiusd", "cap", "fsum7", "dil90", "float")}}
            st["open"].append(p); self.protect(p); self.save(); st["dirty"] = True
            self.tg("🟩 Лонг LF %s відкрито по %s ($%.0f, без плеча): OI $%.1f млн, капіталізація $%.0f млн, фандинг за 7 діб %.2f%%. Стоп %s, тейк %s, до %d діб"
                    % (s, entry, p["usd"], (g.get("oiusd") or 0) / 1e6, (g.get("cap") or 0) / 1e6, g.get("fsum7") or 0, p.get("stop"), p.get("tp"), LF["hold_h"] // 24))

    def on_ps(self, sigs):
        """Шорт PS наживо: вхід по ринку без плеча, одразу стоп 50% і тейк 15% (лімітка), до 14 діб. Лише після /ps; свої ліміти (PS_MAX позицій по PS_USD).
        Одна монета — одна позиція на всі стратегії: якщо монета вже в роботі (шорт, лонг, лімітка) — пропуск."""
        st = self.st; last = st.setdefault("ps_last", {})
        busy = {x["s"] for x in st["pending"] + st["open"]}; held = None
        for g in sigs:
            s = g["s"]
            d = time.strftime("%Y-%m-%d", time.gmtime())
            if st["day"] != d:
                st["day"], st["day_pnl"] = d, 0.0
            why = ("шорт PS не ввімкнено (/ps)" if not st.get("ps_on") else "PS вимкнено умовою зупинки" if st["off"].get("PS") else "пауза (команда /stop)" if st["paused"]
                   else "денний ліміт збитку" if st["day_pnl"] <= -DAILY_LOSS else "максимум шортів PS" if sum(1 for x in st["open"] if "PS" in (x.get("tags") or [])) >= PSL["max"]
                   else "уже в роботі" if s in busy else "монета виключена" if s in EXCLUDE or s in L1_EXCL
                   else "перерва PS по монеті" if now() - last.get(s, 0) < PSL["cool_h"] * 3600_000 else None)
            if why:
                g["skip"] = why; continue
            qty = rnd(PSL["usd"] / g["px"], g["step"])
            if float(qty) <= 0 or float(qty) * g["px"] < g["min_notional"]:
                g["skip"] = "замала сума"; continue
            if held is None:
                try:
                    held = self.b.positions()
                except Exception as e:  # noqa: BLE001
                    log("positions", e); return
            if s in held:
                g["skip"] = "позиція користувача"; continue
            try:
                self.b.prepare(s, PSL["lev"])
                avg, filled = self.b.market_short(s, qty)
            except Exception as e:  # noqa: BLE001
                log("шорт PS не відкрито", s, e); g["skip"] = "помилка заявки"; continue
            if filled <= 0:
                g["skip"] = "не виконано"; continue
            entry = avg or g["px"]; last[s] = now(); g["taken"] = True; busy.add(s)
            p = {"s": s, "side": "S", "tags": ["PS"], "qty": filled, "entry": entry, "usd": round(filled * entry, 2), "t_sig": now(), "t_open": now(),
                 "tick": g["tick"], "step": g["step"], "hold_h": PSL["hold_h"], "stop_pct": PSL["stop"], "tp_pct": PSL["tp"],
                 "sig": {k: g.get(k) for k in ("px", "dtop24", "snet24", "pumps", "oiusd", "cap")}}
            st["open"].append(p); self.protect(p); self.save(); st["dirty"] = True
            if p in st["open"] and not p.get("closing"):
                self.tg("🟥 Шорт PS %s відкрито по %s ($%.0f, без плеча): пампів за 90 днів %d, топ-трейдери за добу %+.2f, на споті продають %+.1f%%. Стоп %s, тейк %s, до %d діб"
                        % (s, entry, p["usd"], int(g.get("pumps") or 0), g.get("dtop24") or 0, (g.get("snet24") or 0) * 100, p.get("stop"), p.get("tp"), PSL["hold_h"] // 24))

    def on_l1(self, sigs):
        """Лонг L1: вхід по ринку, одразу стоп і тейк. Лише після /l1; окремі ліміти (L1_MAX позицій по L1_USD)."""
        st = self.st; last = st.setdefault("l1_last", {})
        busy = {x["s"] for x in st["pending"] + st["open"]}
        held = None; mon = monitoring(st) if sigs else set()
        for g in sigs:
            s = g["s"]
            d = time.strftime("%Y-%m-%d", time.gmtime())
            if st["day"] != d:
                st["day"], st["day_pnl"] = d, 0.0
            why = ("лонг L1 не ввімкнено (/l1)" if not st.get("l1_on") else "сетап L1 вимкнено" if st["off"].get("L1") else "пауза (команда /stop)" if st["paused"]
                   else "денний ліміт збитку" if st["day_pnl"] <= -DAILY_LOSS else "максимум лонгів L1" if sum(1 for x in st["open"] if "L1" in (x.get("tags") or [])) >= L1["max"]
                   else "уже в роботі" if s in busy else "монета виключена" if s in EXCLUDE or s in L1_EXCL
                   else "перерва L1 по монеті" if now() - last.get(s, 0) < L1["cool_h"] * 3600_000
                   else "немає списку Monitoring" if mon is None else "позначка Binance Monitoring" if asset_of(s) in mon else None)
            if why:
                g["skip"] = why; continue
            qty = rnd(L1["usd"] / g["px"], g["step"])
            if float(qty) <= 0 or float(qty) * g["px"] < g["min_notional"]:
                g["skip"] = "замала сума"; continue
            if held is None:
                try:
                    held = self.b.positions()
                except Exception as e:  # noqa: BLE001
                    log("positions", e); return
            if s in held:
                g["skip"] = "позиція користувача"; continue
            try:
                self.b.prepare(s, L1["lev"])
                avg, filled = self.b.market_buy(s, qty)
            except Exception as e:  # noqa: BLE001
                log("лонг L1 не відкрито", s, e); g["skip"] = "помилка заявки"; continue
            if filled <= 0:
                g["skip"] = "не виконано"; continue
            entry = avg or g["px"]; last[s] = now(); g["taken"] = True; busy.add(s)
            p = {"s": s, "side": "L", "tags": ["L1"], "qty": filled, "entry": entry, "usd": round(filled * entry, 2), "t_sig": now(), "t_open": now(),
                 "tick": g["tick"], "step": g["step"], "hold_h": L1["hold_h"], "stop_pct": L1["stop"], "tp_pct": L1["tp"],
                 "sig": {k: g.get(k) for k in ("px", "om", "lo90r", "mp", "liq", "qv24", "imb2", "dep2oi", "d180", "d365", "btc24", "crowd")}}
            st["open"].append(p); self.protect(p); self.save()
            self.tg("🟦 Лонг L1 %s відкрито по %s ($%.0f), OI = %.0f%% капіталізації, від дна 90 днів %+.0f%%. Стоп %s, тейк %s, до %d діб"
                    % (s, entry, p["usd"], (g.get("om") or 0) * 100, (g.get("lo90r") or 0) * 100, p.get("stop"), p.get("tp"), L1["hold_h"] // 24))

    def on_sq(self, s, ep, px, t, info, oi_fn, mon_fn=None):
        """Шорт швидкого сплеску SQ (виклик із потоку SpikeWatch). ep: {"p0", "s0", "hour"}; px — остання ціна; info: tick/step/min_notional/delist/onboard.
        Кожен кандидат пишеться в журнал сигналів — і взятий, і пропущений (з причиною)."""
        st = self.st; p0 = ep["p0"]
        g = {"s": s, "px": px, "p0": p0, "lvl": round(px / p0, 3), "dur": round((t - ep["s0"]) / 60000, 2), "t_sig": t}
        base_why = ("монета виключена" if s in EXCLUDE or s in L1_EXCL or s in SKIP else "оголошено делістинг" if info.get("delist")
                    else "монета молодша за 30 днів" if info.get("onboard", 0) > t - 30 * 86400_000
                    else "ціна вже втекла" if px > SQ["max_over"] * p0 else "сплеск уже згас" if px < SQ["min_in"] * p0 else None)
        if not base_why:
            g["oi_sq"] = oi_fn(s, ep["hour"])
        with self.lock:
            d = time.strftime("%Y-%m-%d", time.gmtime())
            if st["day"] != d:
                st["day"], st["day_pnl"] = d, 0.0
            busy = {x["s"] for x in st["pending"] + st["open"]}
            oi = g.get("oi_sq")
            why = (base_why or ("шорт сплесків не ввімкнено (/sqz)" if not st.get("sq_on") else "SQ вимкнено умовою зупинки" if st["off"].get("SQ")
                   else "пауза (команда /stop)" if st["paused"] else "денний ліміт збитку" if st["day_pnl"] <= -DAILY_LOSS
                   else "максимум угод SQ" if sum(1 for x in st["open"] if "SQ" in (x.get("tags") or [])) >= SQ["max"]
                   else "уже в роботі" if s in busy else "немає даних OI" if oi is None
                   else "OI виріс на %.0f%%" % (oi * 100) if oi > SQ["oi_max"] else None))
            if not why and mon_fn is not None:
                mon = mon_fn()
                why = "немає списку Monitoring" if mon is None else "позначка Binance Monitoring" if asset_of(s) in mon else None
            qty = rnd(SQ["usd"] / px, info["step"])
            if not why and (float(qty) <= 0 or float(qty) * px < info["min_notional"]):
                why = "замала сума"
            if not why:
                try:
                    if s in self.b.positions():
                        why = "позиція користувача"
                except Exception as e:  # noqa: BLE001
                    log("positions", e); why = "немає позицій акаунта"
            avg = filled = 0
            if not why:
                try:
                    self.b.prepare(s, 1)
                    avg, filled = self.b.market_short(s, qty)
                except Exception as e:  # noqa: BLE001
                    log("шорт SQ не відкрито", s, e); why = "помилка заявки"
            if not why and filled <= 0:
                why = "не виконано"
            p = None
            if not why:
                entry = avg or px
                p = {"s": s, "side": "S", "tags": ["SQ"], "qty": filled, "entry": entry, "usd": round(filled * entry, 2), "t_sig": t, "t_open": now(),
                     "tick": info["tick"], "step": info["step"], "hold_h": SQ["hold_h"], "stop_pct": SQ["stop"], "tp_px": p0 * SQ["tp_base"],
                     "sig": {k: g.get(k) for k in ("px", "p0", "lvl", "dur", "oi_sq")}}
                st["open"].append(p)
                try:
                    self.b.add_margin(s, round(p["usd"] * (SQ["margin_x"] - 1), 2))
                except Exception as e:  # noqa: BLE001
                    log("маржу SQ не додано", s, e); self.close(p, "маржу не додано"); self.save()
                    self.tg("⚠️ Шорт сплеску %s закрито одразу: біржа не додала маржу (%s)" % (s, str(e)[:80])); why = "маржу не додано"
            if not why:
                self.protect(p); self.save(); g["taken"] = True
                self.tg("🟥 Шорт сплеску %s по %s ($%.0f, маржа ≈ $%.0f): за %.1f хв +%.0f%% від закриття години, OI %+.0f%%. Стоп %s, тейк %s, до %d діб"
                        % (s, p["entry"], p["usd"], p["usd"] * SQ["margin_x"], g["dur"], (px / p0 - 1) * 100, (oi or 0) * 100, p.get("stop"), p.get("tp"), SQ["hold_h"] // 24))
            if why:
                g["skip"] = why
            last = st.setdefault("sq_last", []); last.append({k: g.get(k) for k in ("s", "px", "p0", "lvl", "dur", "oi_sq", "taken", "skip", "t_sig")}); del last[:-30]
            sig_journal([dict(last[-1], tags=["SQ"])]); st["dirty"] = True
            log("SQ кандидат", s, "взято" if g.get("taken") else why)
        return g

    def dip_note(self, p):
        """Запис для журналу: наскільки ціна впала після сигналу, перш ніж дійти до лімітки. На угоду не впливає."""
        try:
            k = self.api.pub("/fapi/v1/klines", symbol=p["s"], interval="5m", startTime=p["t_sig"], limit=100)
            px = float((p.get("sig") or {}).get("px") or 0)
            if k and px > 0:
                p["dip"] = round(min(float(x[3]) for x in k) / px - 1, 4)
            p["fill_h"] = round((p["t_open"] - p["t_sig"]) / 3600_000, 2)
        except Exception:  # noqa: BLE001
            pass

    # ---- супровід
    def protect(self, p):
        """Ставить стоп і тейк. Якщо якийсь спрацював би одразу — закриває по ринку."""
        sq = "SQ" in (p.get("tags") or []); own = "PS" in (p.get("tags") or []) and bool(p.get("stop_pct")) and bool(p.get("tp_pct"))
        if p.get("side") == "L":
            stop = rnd(p["entry"] * (1 - p.get("stop_pct", L1["stop"])), p["tick"]); tp = rnd(p["entry"] * (1 + p.get("tp_pct", L1["tp"])), p["tick"]); cs = "SELL"
        elif sq:
            stop = rnd(p["entry"] * (1 + p.get("stop_pct", SQ["stop"])), p["tick"]); tp = rnd(p["tp_px"], p["tick"]); cs = "BUY"   # тейк — повернення до +30% від бази
        elif own:
            stop = rnd(p["entry"] * (1 + p["stop_pct"]), p["tick"]); tp = rnd(p["entry"] * (1 - p["tp_pct"]), p["tick"]); cs = "BUY"   # шорт PS: стоп і тейк у % від входу
        else:
            stop = rnd(p["entry"] * (1 + STOP) + float(p["tick"]), p["tick"]); tp = rnd(p["entry"] * (1 - TP), p["tick"]); cs = "BUY"
        qty = rnd(p["qty"], p["step"]); p["algo"] = []
        if p.get("tp_oid"):
            self.b.cancel(p["s"], p.pop("tp_oid"))                              # стара лімітка-тейк (ставимо заново)
        try:
            p["algo"].append(self.b.protect(p["s"], "STOP_MARKET", stop, qty, cs))
            if cs == "SELL" or sq or own:
                try:
                    p["tp_oid"] = self.b.limit_close(p["s"], qty, tp, cs); p["tp_chk"] = now()
                except Exception as e:  # noqa: BLE001
                    log("тейк ліміткою не став, ставлю по тригеру", p["s"], e)
                    p["algo"].append(self.b.protect(p["s"], "TAKE_PROFIT_MARKET", tp, qty, cs))
            else:
                p["algo"].append(self.b.protect(p["s"], "TAKE_PROFIT_MARKET", tp, qty, cs))
            p["stop"], p["tp"], p["protected"] = float(stop), float(tp), True
        except Exception as e:  # noqa: BLE001
            log("захист не поставлено", p["s"], e)
            self.close(p, "захист не став: " + str(e)[:60])

    def close(self, p, reason):
        """Закриває по ринку тільки кількість бота (reduceOnly) і знімає тільки його захисні ордери."""
        try:
            self.b.cancel_protect(p["s"], p.get("algo")); p["protected"] = False
            if p.get("tp_oid"):
                self.b.cancel(p["s"], p["tp_oid"])
            amt = self.b.positions().get(p["s"], 0.0)
            if p.get("side") == "L" and amt > 0:
                self.b.market_close(p["s"], rnd(min(amt, p["qty"]), p["step"]), "SELL")
            elif p.get("side") != "L" and amt < 0:
                self.b.market_close(p["s"], rnd(min(abs(amt), p["qty"]), p["step"]))
            p["closing"] = reason; p["gone"] = True
        except Exception as e:  # noqa: BLE001
            log("закриття не вдалось", p["s"], e); self.tg("⚠️ Не вдалось закрити %s: %s" % (p["s"], str(e)[:80]))

    def allowed(self, q):
        """Чи лімітка ще відповідає чинним правилам (після /v2 лімітки старих сетапів знімаються, а не наливаються)."""
        cfg = self.st.get("cfg") or {}
        if cfg.get("setups") and not any(t in cfg["setups"] for t in q.get("tags") or []):
            return False
        return not (cfg.get("max_oi") and ((q.get("sig") or {}).get("oiusd") or 0) >= cfg["max_oi"])

    def tick(self):
        st = self.st
        for q in list(st["pending"]):
            try:
                o = self.b.order(q["s"], q["oid"])
            except Exception as e:  # noqa: BLE001
                log("order", q["s"], e); continue
            stale = not self.allowed(q)
            if stale and o["filled"] == 0 and o["status"] == "NEW":
                self.b.cancel(q["s"], q["oid"]); st["pending"].remove(q); self.save()
                self.tg("🚫 Лімітку %s знято: сетап %s не відповідає чинним правилам" % (q["s"], "+".join(q.get("tags") or []))); continue
            expired = now() - q["t_sig"] > LIM_WAIT_H * 3600_000 or stale
            if o["filled"] > 0 and (o["status"] == "FILLED" or expired):
                if o["status"] != "FILLED":
                    self.b.cancel(q["s"], q["oid"])
                p = dict(q, t_open=now(), entry=o["avg"] or q["price"], qty=o["filled"], usd=round(o["filled"] * (o["avg"] or q["price"]), 2))
                if p.pop("protected", None):
                    self.b.cancel_protect(q["s"], q.get("algo"))   # був частковий захист — ставимо заново на повну кількість
                st["pending"].remove(q); st["open"].append(p)
                self.protect(p); self.dip_note(p); self.save()
                self.tg("🔴 Шорт %s відкрито по %s, стоп %s, тейк %s" % (p["s"], p["entry"], p.get("stop"), p.get("tp")))
            elif o["filled"] > 0 and not q.get("protected"):
                part = dict(q, entry=o["avg"] or q["price"], qty=o["filled"])          # часткове виконання: захист одразу на виконану частину
                self.protect(part); q["protected"], q["algo"] = part.get("protected", False), part.get("algo", []); self.save()
            elif o["status"] in ("CANCELED", "EXPIRED", "REJECTED") or expired:
                if o["status"] == "NEW":
                    self.b.cancel(q["s"], q["oid"])
                st["pending"].remove(q); self.save()
        if not st["open"]:
            return
        try:
            held = self.b.positions()
        except Exception as e:  # noqa: BLE001
            log("positions", e); return
        for p in list(st["open"]):
            amt = held.get(p["s"], 0.0)
            ps = "open"
            if amt != 0 and p.get("protected"):
                try:
                    ps = self.b.protect_state(p["s"], p.get("algo"))
                except Exception as e:  # noqa: BLE001
                    log("protect_state", p["s"], e); continue
                if ps == "lost":
                    self.b.cancel_protect(p["s"], p.get("algo")); p["protected"] = False     # захист зник — нижче поставимо заново
            if amt != 0 and p.get("tp_oid") and p.get("protected") and now() - p.get("tp_chk", 0) > 60_000 and ps == "open":
                p["tp_chk"] = now()
                try:
                    if self.b.order(p["s"], p["tp_oid"])["status"] in ("CANCELED", "EXPIRED", "REJECTED"):
                        p["protected"] = False                                     # лімітку-тейк зняли — нижче поставимо захист заново
                except Exception as e:  # noqa: BLE001
                    log("tp order", p["s"], e)
            if amt == 0 or ps == "done" or p.get("gone"):
                self.b.cancel_protect(p["s"], p.get("algo"))
                if p.get("tp_oid"):
                    try:
                        self.b.cancel(p["s"], p["tp_oid"])
                    except Exception:  # noqa: BLE001
                        pass
                try:
                    net = self.b.net_usd(p["s"], p["t_open"] - 60_000)
                except Exception:  # noqa: BLE001
                    net = 0.0
                st["open"].remove(p); st["closed_at"][p["s"]] = now(); st["day_pnl"] += net
                rec = {"s": p["s"], "side": p.get("side", "S"), "tags": p["tags"], "t_open": p["t_open"], "t_close": now(), "entry": p["entry"], "usd": p["usd"],
                       "net_usd": round(net, 4), "net_pct": round(net / p["usd"] * 100, 2) if p["usd"] else 0, "reason": p.get("closing", "стоп/тейк"), "mode": MODE,
                       "sig": {k: v for k, v in (p.get("sig") or {}).items() if k in ("f", "fint", "r24", "r168", "oi24", "oi6", "imb2", "a5v", "b5v", "full5", "om", "lo90r", "mp", "liq", "crowd", "dep2oi", "d180", "d365", "btc24",
                                                                                     "p0", "lvl", "dur", "oi_sq", "oiusd", "cap", "fsum7", "dil90", "float", "dtop24", "snet24", "pumps")},
                       "dip": p.get("dip"), "fill_h": p.get("fill_h"), "ext": p.get("ext"), "ext_om": p.get("ext_om")}
                with open(TRADES, "a") as f:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                self.autodisable(); self.save(); st["dirty"] = True
                self.tg("%s %s%s закрито: %+.2f$ (%+.1f%%), %s. За добу %+.2f$" % ("🟢" if net > 0 else "⚪", "лонг LF " if "LF" in (p.get("tags") or []) else "лонг L1 " if p.get("side") == "L" else "шорт сплеску " if "SQ" in (p.get("tags") or []) else "шорт PS " if "PS" in (p.get("tags") or []) else "",
                                                                         p["s"], net, rec["net_pct"], rec["reason"], st["day_pnl"]))
            elif not p.get("protected") and not p.get("closing"):
                self.b.cancel_protect(p["s"], p.get("algo")); self.protect(p); self.save()
            elif p.get("side") == "L" and p["s"] in {x[0] for x in DELIST} and not p.get("closing"):
                self.close(p, "оголошено делістинг"); self.save()                 # не чекати стопу: після оголошення ціна зазвичай падає
            elif now() - p["t_open"] > p.get("hold_h", HOLD_H) * 3600_000 and not p.get("closing"):
                if not self.l1_extend(p):
                    self.close(p, "час")
                self.save()

    def l1_extend(self, p):
        """Кінець строку лонгу L1: якщо OI/кап монети ще >= L1["ext_om"] — тримати ще L1["ext_h"] годин із тими самими стопом і тейком (один раз).
        True — зараз не закривати. Даних немає — чекаємо до години (перевірка раз на 5 хв), потім закриваємо за часом, як раніше."""
        if "L1" not in (p.get("tags") or []) or p.get("ext") or not L1["ext_h"] or not L1["ext_om"]:
            return False
        if now() - p.get("ext_chk", 0) < 300_000:
            return True
        p["ext_chk"] = now(); om = l1_om(self.api, p["s"])
        if om is None:
            return now() - p["t_open"] - p.get("hold_h", L1["hold_h"]) * 3600_000 <= 3600_000
        p["ext_om"] = round(om, 3)
        if not (L1["ext_om"] <= om <= 5):
            log("L1 %s: кінець строку, OI/кап %.3f < %.2f — закриваю за часом" % (p["s"], om, L1["ext_om"])); return False
        p["ext"] = 1; p["hold_h"] = p.get("hold_h", L1["hold_h"]) + L1["ext_h"]
        self.tg("⏳ Лонг L1 %s: строк минув, OI/кап %.0f%% (поріг %.0f%%) — тримаю ще %d діб, стоп і тейк ті самі" % (p["s"], om * 100, L1["ext_om"] * 100, L1["ext_h"] // 24))
        return True

    def autodisable(self):
        """Умови зупинки. Старі сетапи S8 / S5: останні 30 угод у середньому гірші за -0.5%. Шорт v2 (S1b): лише просадка від піку закритих угод >= V2_KILL_DD."""
        try:
            allrows = [json.loads(x) for x in open(TRADES) if x.strip()]; rows = allrows[-400:]
        except Exception:  # noqa: BLE001
            return
        for tag in ("S8", "S5"):
            r = [x["net_pct"] for x in rows if tag in x["tags"] and x.get("mode") == MODE][-30:]
            if len(r) >= 30 and sum(r) / len(r) < -0.5 and not self.st["off"].get(tag):
                self.st["off"][tag] = True
                self.tg("⛔ Сетап %s вимкнено: останні 30 угод у середньому %.2f%%" % (tag, sum(r) / len(r)))
        cum = peak = 0.0; n = 0                                                        # шорт v2: просадка від піку (погоджено 24.12.2026)
        for x in allrows:
            if "S1b" in x["tags"] and x.get("mode") == MODE:
                n += 1; cum += x["net_usd"]; peak = max(peak, cum)
        if not self.st["off"].get("S1b") and peak - cum >= V2_KILL_DD:
            self.st["off"]["S1b"] = True
            self.tg("⛔ Шорт v2 вимкнено: %d угод, разом %+.0f$, просадка від піку $%.0f (умова: просадка $%.0f). Назад: /v2" % (n, cum, peak - cum, V2_KILL_DD))
        # L1, LF, PS (з 24.12.2026): лише просадка від піку закритих угод. Правила «після N угод середнє < 0» знято: на моделі вони вимикали LF у 52%, PS у 43%, L1 у 9% запусків, і щоразу даремно (research/HYPOTHESES.md, KILLS)
        for tag, cfg, name, cmd in (("L1", L1, "Лонг L1", "/l1"), ("LF", LF, "Лонг LF", "/lf"), ("PS", PSL, "Шорт PS", "/ps")):
            cum = peak = 0.0; n = 0
            for x in allrows:
                if tag in x["tags"] and x.get("mode") == MODE:
                    n += 1; cum += x["net_usd"]; peak = max(peak, cum)
            if not self.st["off"].get(tag) and peak - cum >= cfg["kill_usd"]:
                self.st["off"][tag] = True
                self.tg("⛔ %s вимкнено: %d угод, разом %+.0f$, просадка від піку $%.0f (умова: просадка $%.0f). Назад: %s" % (name, n, cum, peak - cum, cfg["kill_usd"], cmd))
        r = [x for x in rows if "SQ" in x["tags"] and x.get("mode") == MODE]           # шорт сплесків: 2 «ліквідації» або сумарний збиток SQ_KILL_USD
        nliq = sum(1 for x in r if x["net_pct"] <= -100); tot = sum(x["net_usd"] for x in r)
        if not self.st["off"].get("SQ") and (nliq >= SQ["kill_liq"] or tot <= -SQ["kill_usd"]):
            self.st["off"]["SQ"] = True
            self.tg("⛔ Шорт сплесків SQ вимкнено: %d угод, зі збитком понад 100%% — %d, разом %+.0f$ (умова: %d таких угод або збиток $%.0f)" % (len(r), nliq, tot, SQ["kill_liq"], SQ["kill_usd"]))

    def watch_text(self, items):
        if not items:
            return "Кандидатів на ракету зараз немає."
        L = ["👀 Кандидати на ракету (це НЕ сигнал: у ~95% випадків ракети не буде):"]
        for w in sorted(items, key=lambda x: (not x.get("serial"), x["kind"], -x["oi72"])):
            L.append("%s%s %s ціна %s | OI за 3 доби %+.0f%% | від дна %+.0f%% | розмах 3 діб %.0f%% | %s | фандинг %+.3f%%%s" % (
                "🔁" if w.get("serial") else "", "🅰" if w["kind"] == "A" else "🅱", w["s"][:-4], w["px"], w["oi72"] * 100, w["from_lo"] * 100, w["rng3"] * 100,
                "без споту" if w["nospot"] else "є спот", w["f"], (" | ракета %d дн. тому" % w["serial"] if w.get("serial") else "") + (" | ⚠️ ДЕЛІСТИНГ ф'ючерсу" if w.get("delist") else "")))
        if any(w.get("serial") for w in items):
            L.append("🔁 серійна: ця монета вже давала +100% за 3 доби протягом 90 днів — шанс приблизно вдвічі вищий (🅰 ~8–10%, 🅱 ~6–7%).")
        L.append("🅰 без споту + OI росте + далеко від дна (ракета +100% за 3 доби в ~5% випадків). 🅱 гойдає + OI росте (~2.5%).")
        return "\n".join(L)

    def on_watch(self):
        """Після скану: зберегти список і написати про нових кандидатів (не частіше ніж раз на добу на монету)."""
        try:
            st = self.st; seen = st.setdefault("watch_seen", {})
            st["watch"] = list(WATCH)
            new = [w for w in WATCH if now() - seen.get(w["s"], 0) > 24 * 3600_000]
            for w in new:
                seen[w["s"]] = now()
            if new:
                self.tg(self.watch_text(new))
        except Exception as e:  # noqa: BLE001
            log("watch:", type(e).__name__, str(e)[:100])

    def report(self):
        """Знімок стану для аналізу: без ключів і токенів."""
        st = self.st
        try:
            bal = self.b.balance()
        except Exception:  # noqa: BLE001
            bal = None
        keep = ("s", "side", "tags", "entry", "price", "stop", "tp", "tp_px", "qty", "usd", "t_sig", "t_open", "hold_h", "protected", "closing", "sig", "ext", "ext_om")
        rep = {"updated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "mode": MODE, "capital": CAPITAL, "trade_usd": TRADE_USD, "max_pos": MAX_POS,
               "lev": st.get("lev") or LEV, "stop": STOP, "tp": TP, "lim": LIM, "fund_min": FUND_MIN, "exclude": sorted(EXCLUDE), "paused": st["paused"],
               "day": st["day"], "day_pnl": round(st["day_pnl"], 4), "balance": bal, "regime": st.get("regime"), "off": st["off"],
               "open": [{k: p.get(k) for k in keep if k in p} for p in st["open"]],
               "pending": [{k: p.get(k) for k in keep if k in p} for p in st["pending"]],
               "last_signals": st.get("last_sigs"), "rules": st.get("cfg") or {}, "l1": dict(L1, on=bool(st.get("l1_on")), last=st.get("last_l1")), "lf": dict(LF, on=bool(st.get("lf_on")), last=st.get("last_lf")), "ps": dict(PSL, on=bool(st.get("ps_on")), last=st.get("last_ps")),
               "sq": dict(SQ, on=bool(st.get("sq_on")), last=st.get("sq_last")), "watch": st.get("watch"), "paper": (st.get("paper") or {}).get("items"), "log": RECENT[-100:],
               "mem": list(mem_mb()), "up_h": round((time.time() - BORN) / 3600, 2)}
        try:                                                                     # нереалізований результат позицій бота за даними біржі (для оглядів; раніше оцінювався за сторонніми цінами)
            up = self.b.upnl() if hasattr(self.b, "upnl") else {}
            rep["upnl"] = {p["s"]: round(float(up[p["s"]]), 2) for p in st["open"] if p["s"] in up}
        except Exception:  # noqa: BLE001
            rep["upnl"] = None
        try:
            trades = open(TRADES).read()
        except Exception:  # noqa: BLE001
            trades = ""
        try:
            paper = open(PAPER).read()
        except Exception:  # noqa: BLE001
            paper = ""
        try:
            sgn = "".join(open(SIGNALS).readlines()[-3000:])
        except Exception:  # noqa: BLE001
            sgn = ""
        try:
            agj = "".join(open(os.path.join(SDIR, "agent.jsonl")).readlines()[-2000:])       # журнал агента (окремий сервіс altagent)
        except Exception:  # noqa: BLE001
            agj = ""
        return {"status.json": json.dumps(rep, ensure_ascii=False, indent=1), "trades.jsonl": trades, "paper.jsonl": paper, "signals.jsonl": sgn, "agent.jsonl": agj}

    def status(self):
        st = self.st; bal = ("%.2f / вільно %.2f" % self.b.balance()) if MODE != "dry" else "холостий режим"
        try:
            rows = [json.loads(x) for x in open(TRADES) if x.strip()]
        except Exception:  # noqa: BLE001
            rows = []
        rows = [x for x in rows if x.get("mode") == MODE]
        tot = sum(x["net_usd"] for x in rows); win = sum(1 for x in rows if x["net_usd"] > 0)
        lines = ["Режим: %s%s" % (MODE, " (ПАУЗА)" if st["paused"] else ""), "Баланс: " + bal,
                 "Відкрито: %d, ліміток: %d, угода $%.0f, ліміт $%.0f, плече нових шортів %dx" % (len(st["open"]), len(st["pending"]), TRADE_USD, CAPITAL, st.get("lev") or LEV),
                 "Закрито угод: %d, у плюсі %d, разом %+.2f$, за добу %+.2f$" % (len(rows), win, tot, st["day_pnl"]),
                 "Ринок: %s" % json.dumps(st.get("regime", {}), ensure_ascii=False), rules_text(st)]
        try:                                                                     # загальний підсумок: закриті + відкриті зараз (прохання користувача 15.12.2026)
            up = self.b.upnl() if hasattr(self.b, "upnl") else {}
            grp = {}
            for p in st["open"]:
                tg_ = p.get("tags") or []; k = "L1" if "L1" in tg_ else "LF" if "LF" in tg_ else "SQ" if "SQ" in tg_ else "PS" if "PS" in tg_ else "шорти v2"
                grp[k] = grp.get(k, 0.0) + up.get(p["s"], 0.0)
            utot = sum(grp.values())
            if up:
                lines.append("Відкриті позиції зараз: %+.2f$ (%s). РАЗОМ із закритими: %+.2f$" % (utot, ", ".join("%s %+.0f$" % kv for kv in sorted(grp.items())), tot + utot))
        except Exception as e:  # noqa: BLE001
            log("status: нереалізований результат недоступний:", repr(e)[:120])
        v2 = [x for x in rows if not any(t in x["tags"] for t in ("L1", "LF", "SQ", "PS"))]
        lines.append("Шорти v2 (і старі S8): %sзакрито %d, у плюсі %d, разом %+.2f$" % ("нові входи вимкнено; " if st["off"].get("S1b") else "", len(v2), sum(1 for x in v2 if x["net_usd"] > 0), sum(x["net_usd"] for x in v2)))
        l1 = [x for x in rows if "L1" in x["tags"]]
        lines.append("Лонг L1: %s, відкрито %d з %d по $%.0f, закрито %d, разом %+.2f$" % ("вимкнено умовою зупинки" if st["off"].get("L1") else "увімкнено" if st.get("l1_on") else "вимкнено (/l1 — увімкнути)",
                     sum(1 for p in st["open"] if "L1" in (p.get("tags") or [])), L1["max"], L1["usd"], len(l1), sum(x["net_usd"] for x in l1)))
        lf = [x for x in rows if "LF" in x["tags"]]
        lines.append("Лонг LF (малі гроші): %s, відкрито %d з %d по $%.0f, закрито %d, разом %+.2f$" % (
            "вимкнено умовою зупинки" if st["off"].get("LF") else "увімкнено" if st.get("lf_on") else "вимкнено (/lf — увімкнути)",
            sum(1 for p in st["open"] if "LF" in (p.get("tags") or [])), LF["max"], LF["usd"], len(lf), sum(x["net_usd"] for x in lf)))
        ps = [x for x in rows if "PS" in x["tags"]]
        lines.append("Шорт PS: %s, відкрито %d з %d по $%.0f, закрито %d, разом %+.2f$" % (
            "вимкнено умовою зупинки" if st["off"].get("PS") else "увімкнено" if st.get("ps_on") else "вимкнено (/ps — увімкнути)",
            sum(1 for p in st["open"] if "PS" in (p.get("tags") or [])), PSL["max"], PSL["usd"], len(ps), sum(x["net_usd"] for x in ps)))
        sq = [x for x in rows if "SQ" in x["tags"]]; cand = st.get("sq_last") or []
        lines.append("Шорт сплесків SQ: %s, відкрито %d з %d по $%.0f (маржа $%.0f), закрито %d, разом %+.2f$; кандидатів у журналі %d%s" % (
                     "вимкнено умовою зупинки" if st["off"].get("SQ") else "увімкнено" if st.get("sq_on") else "вимкнено (/sqz — увімкнути)",
                     sum(1 for p in st["open"] if "SQ" in (p.get("tags") or [])), SQ["max"], SQ["usd"], SQ["usd"] * SQ["margin_x"], len(sq), sum(x["net_usd"] for x in sq),
                     len(cand), (", останній %s: %s" % (cand[-1]["s"], "взято" if cand[-1].get("taken") else cand[-1].get("skip"))) if cand else ""))
        pi = (st.get("paper") or {}).get("items") or []
        lines.append("Папір WS2 (без грошей): відкрито %s; подробиці: /paper" % ", ".join("%s %d" % (r, sum(1 for x in pi if x.get("rule") == r)) for r in N3_RULES))
        lines += ["  %s%s вхід %s стоп %s тейк %s" % ("лонг LF " if "LF" in (p.get("tags") or []) else "лонг " if p.get("side") == "L" else "сплеск " if "SQ" in (p.get("tags") or []) else "шорт PS " if "PS" in (p.get("tags") or []) else "", p["s"], p["entry"], p.get("stop"), p.get("tp")) for p in st["open"]]
        return "\n".join(lines)


class SpikeWatch:
    """Потік шорту сплесків SQ: ціни всіх ф'ючерсів щосекунди одним запитом; для монет у сплеску — ще й максимум поточної хвилини,
    щоб не пропустити голку між опитуваннями. Ордерів сам не ставить — передає кандидата в Bot.on_sq."""
    def __init__(self, api, bot, clock=None):
        self.api, self.bot, self.clock = api, bot, clock or now
        self.last, self.base, self.ep, self.cool, self.info = {}, {}, {}, {}, {}
        self.t_info, self.pause_until = 0, 0.0

    def refresh(self):
        info = {}
        for s in self.api.pub("/fapi/v1/exchangeInfo")["symbols"]:
            if s.get("status") != "TRADING" or s.get("contractType") != "PERPETUAL" or s.get("quoteAsset") != "USDT" or s.get("underlyingType") not in (None, "COIN"):
                continue
            f = {x["filterType"]: x for x in s["filters"]}
            info[s["symbol"]] = {"tick": f["PRICE_FILTER"]["tickSize"], "step": f["LOT_SIZE"]["stepSize"], "min_notional": float(f.get("MIN_NOTIONAL", {}).get("notional", 5)),
                                 "delist": int(s.get("deliveryDate") or 4133404800000) < now() + 365 * 86400_000, "onboard": int(s.get("onboardDate") or 0)}
        if info:
            self.info = info
        self.t_info = self.clock()

    def oi(self, s, hour):
        """Зміна OI від початку години hour до останнього 5-хвилинного значення (як у перевірці на історії)."""
        try:
            rows = self.api.pub("/futures/data/openInterestHist", symbol=s, period="5m", limit=30)
            pre = [float(r["sumOpenInterest"]) for r in rows if int(r["timestamp"]) <= hour * 3600_000]
            cur = float(rows[-1]["sumOpenInterest"])
            return cur / pre[-1] - 1 if pre and pre[-1] > 0 else None
        except Exception:  # noqa: BLE001
            return None

    def minute_high(self, s):
        try:
            return float(self.api.pub("/fapi/v1/klines", symbol=s, interval="1m", limit=1)[-1][2])
        except Exception:  # noqa: BLE001
            return None

    def step(self, prices, t):
        """prices: {символ: остання ціна}; t: мс. Повертає список кандидатів, переданих у Bot.on_sq."""
        hour = t // 3600_000; trig = []; act = []
        for s, px in prices.items():
            if s not in self.info or not px > 0:
                continue
            lp = self.last.get(s)
            if lp and lp[1] == hour - 1:
                self.base[s] = (hour, lp[0])                       # база: остання ціна попередньої години
            self.last[s] = (px, hour)
            e = self.ep.get(s)
            if e is None:
                b = self.base.get(s)
                if b and b[0] == hour and px >= SQ["lo"] * b[1] and t - self.cool.get(s, -10 ** 15) > SQ["cool_h"] * 3600_000:
                    self.ep[s] = {"p0": b[1], "s0": t, "hour": hour}; self.cool[s] = t
                continue
            if t - e["s0"] > SQ["fast_min"] * 60_000:
                self.ep.pop(s, None); continue                     # повільний сплеск — не беремо
            if px >= SQ["hi"] * e["p0"]:
                self.ep.pop(s, None); trig.append((s, e, px))
            else:
                act.append((px / e["p0"], s, e, px))
        for _, s, e, px in sorted(act, reverse=True)[:8]:          # голка між опитуваннями: максимум поточної хвилини (не більше 8 запитів)
            mh = self.minute_high(s)
            if mh and mh >= SQ["hi"] * e["p0"]:
                self.ep.pop(s, None); trig.append((s, e, px))
        for s, e, px in trig:
            try:
                self.bot.on_sq(s, e, px, t, self.info[s], self.oi, lambda: monitoring(self.bot.st))
            except Exception as ex:  # noqa: BLE001
                log("SQ:", s, type(ex).__name__, str(ex)[:120])
        return trig

    def run(self):
        while True:
            t0 = time.time()
            try:
                if self.clock() - self.t_info > 3600_000:
                    self.refresh()
                if t0 >= self.pause_until:
                    self.step({r["symbol"]: float(r["price"]) for r in self.api.pub("/fapi/v1/ticker/price")}, self.clock())
            except ApiError as e:
                if e.code in (429, 418, -1003):
                    self.pause_until = time.time() + 60; log("SQ: ліміт запитів Binance, пауза 60 с")
                else:
                    log("SQ:", e)
            except Exception as e:  # noqa: BLE001
                log("SQ:", type(e).__name__, str(e)[:120]); time.sleep(5)
            time.sleep(max(0.05, SQ["poll"] - (time.time() - t0)))


def sig_journal(rows):
    """Дописує всі сигнали скану (взяті й пропущені) у журнал для подальшого аналізу."""
    try:
        t = now()
        with open(SIGNALS, "a") as f:
            for r in rows:
                f.write(json.dumps(dict(r, t=t, mode=MODE), ensure_ascii=False) + "\n")
    except Exception as e:  # noqa: BLE001
        log("signals:", e)


def rules_text(st):
    cfg = st.get("cfg") or {}
    if not cfg.get("setups") and not cfg.get("max_oi"):
        return "Правила: v1 (S8 + S1b + S5, будь-який OI)"
    return "Правила: v2 (сетапи %s, OI монети < $%.0f млн)" % ("+".join(cfg.get("setups") or ["усі"]), (cfg.get("max_oi") or 0) / 1e6)


def make_tg():
    tok, chat = E("TG_TOKEN"), E("TG_CHAT")
    if not tok or not chat:
        return (lambda m: log("TG:", m)), (lambda: [])
    base = "https://api.telegram.org/bot" + tok
    off = {"v": 0}; born = time.time() - 3
    def send(m):
        log("TG:", m)
        try:
            urllib.request.urlopen(urllib.request.Request(base + "/sendMessage", data=urllib.parse.urlencode({"chat_id": chat, "text": m[:3900]}).encode()), timeout=10)
        except Exception:  # noqa: BLE001
            pass
    def poll():
        try:
            with urllib.request.urlopen(base + "/getUpdates?timeout=0&offset=%d" % off["v"], timeout=10) as r:
                ups = json.loads(r.read().decode()).get("result", [])
        except Exception:  # noqa: BLE001
            return []
        out = []
        for u in ups:
            off["v"] = u["update_id"] + 1
            m = u.get("message") or {}
            if m.get("date", born) < born:
                continue                                           # команда, надіслана до запуску (зокрема /update, що нас перезапустив)
            if str((m.get("chat") or {}).get("id")) == str(chat) and m.get("text"):
                out.append(m["text"].strip().lower())
        return out
    return send, poll


BORN = time.time()                   # момент запуску процесу


def git_update(tg, force=False):
    """dry/testnet оновлюються самі; live — тільки за командою /update з твого Telegram.
    Оновленням вважається і випадок, коли код уже стягнули вручну (git pull): файл на диску новіший за запущений процес."""
    try:
        subprocess.run(["git", "-C", REPO, "fetch", "-q", "origin", "main"], timeout=60, check=True)
        diff = subprocess.run(["git", "-C", REPO, "diff", "--name-only", "HEAD", "origin/main", "--", "bot/", "agent/", "collector/"], capture_output=True, text=True, timeout=30).stdout.strip()   # агент і записувач оновлюються разом із ботом
    except Exception:  # noqa: BLE001
        return None                                                  # не вдалося звʼязатися з репозиторієм: це не «оновлень немає»
    try:
        stale = os.path.getmtime(os.path.abspath(__file__)) > BORN
    except OSError:
        stale = False
    if not diff and not stale:
        return False
    if MODE == "live" and not force:
        return True
    if diff:
        subprocess.run(["git", "-C", REPO, "merge", "-q", "--ff-only", "origin/main"], timeout=60)
    note_exit("оновлення коду (%s)" % ("команда /update" if force else "автоматично, режим %s" % MODE))
    tg("♻️ Бот оновлено, перезапуск"); sys.exit(0)


def selftest():
    """Перевірка звʼязку. dry: один скан ринку. testnet/live: повний круг на мінімальній сумі (~$7):
    лімітка далеко від ціни -> скасування; шорт по ринку -> стоп і тейк -> перевірка -> зняття -> закриття."""
    api = Api(LIVE_URL)
    sigs, regime = scan(api)
    print("1. Скан ринку: ок. Сигналів зараз:", len(sigs), [g["s"] + ":" + "+".join(g["tags"]) for g in sigs], "| ринок:", regime)
    if MODE == "dry":
        print("Режим dry: ордери не перевіряються. ГОТОВО."); return
    b = LiveBroker(Api(TEST_URL if MODE == "testnet" else LIVE_URL, E("BINANCE_KEY"), E("BINANCE_SECRET")))
    b.check(); print("2. Ключ приймається, режим позицій One-way: ок")
    print("3. Баланс USDT: %.2f, вільно %.2f" % b.balance())
    held = b.positions(); print("4. Твої відкриті позиції (бот їх не чіпає):", sorted(held) or "немає")
    info = {x["symbol"]: x for x in b.a.pub("/fapi/v1/exchangeInfo")["symbols"]}
    sym = next(x for x in ("DOGEUSDT", "XRPUSDT", "ADAUSDT", "TRXUSDT", "XLMUSDT") if x in info and x not in held and x not in EXCLUDE)
    f = {x["filterType"]: x for x in info[sym]["filters"]}
    tick, step, mn = f["PRICE_FILTER"]["tickSize"], f["LOT_SIZE"]["stepSize"], float(f.get("MIN_NOTIONAL", {}).get("notional", 5))
    px = float(b.a.pub("/fapi/v1/ticker/price", symbol=sym)["price"])
    qty = rnd(max(mn * 1.4, 7) / px, step)
    print("5. Тест на %s: %s шт. (~$%.2f)" % (sym, qty, float(qty) * px))
    opened, ids = False, []
    try:
        b.prepare(sym); print("6. Ізольована маржа і плече %dx: ок" % LEV)
        oid = b.limit_sell(sym, qty, rnd(px * 1.04, tick), "abtest%d" % (now() % 10 ** 9))
        st = b.order(sym, oid)["status"]; b.cancel(sym, oid)
        print("7. Лімітка на +4%% поставлена (%s) і скасована (%s): ок" % (st, b.order(sym, oid)["status"]))
        b.market_sell(sym, qty); opened = True; time.sleep(1)
        amt = b.positions().get(sym, 0.0); assert amt < 0, "позиція не зʼявилась"
        print("8. Шорт по ринку відкрито:", amt)
        ids.append(b.protect(sym, "STOP_MARKET", rnd(px * 1.08, tick), qty))
        ids.append(b.protect(sym, "TAKE_PROFIT_MARKET", rnd(px * 0.88, tick), qty))
        time.sleep(1); stt = b.protect_state(sym, ids); assert stt == "open", "захисні ордери не видно: " + stt
        print("9. Стоп і тейк стоять на біржі: ок", ids)
        b.cancel_protect(sym, ids); ids = []; time.sleep(1)
        print("10. Стоп і тейк знято: ок")
    finally:
        if ids:
            b.cancel_protect(sym, ids)
        if opened:
            b.market_close(sym, qty); time.sleep(1)
            left = b.positions().get(sym, 0.0)
            print("11. Позицію закрито по ринку. Залишок:", left)
            assert left == 0, "ПОЗИЦІЯ НЕ ЗАКРИЛАСЬ — закрий %s вручну в застосунку" % sym
    time.sleep(2)
    print("12. Результат тесту: %+.4f$ (комісії)" % b.net_usd(sym, now() - 120_000))
    print("ГОТОВО: усі перевірки пройдено.")


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "selftest":
        return selftest()
    if MODE not in ("dry", "testnet", "live"):
        raise SystemExit("MODE має бути dry, testnet або live")
    os.makedirs(SDIR, exist_ok=True)
    pe = prev_exit(); beat()                                          # діагностика перезапусків: чим закінчився попередній запуск; позначка «живий»
    try:
        import signal

        def _term(signum, frame):                                     # systemd зупиняє чи перезапускає службу або сервер вимикається
            note_exit("сигнал зупинки від системи (SIGTERM: перезапуск служби або вимкнення сервера)"); os._exit(0)
        signal.signal(signal.SIGTERM, _term)
    except Exception:  # noqa: BLE001
        pass
    try:
        st = json.load(open(STATE))
    except Exception:  # noqa: BLE001
        st = {}
    data_api = Api(LIVE_URL)                                          # сигнали завжди з реального ринку
    if MODE == "dry":
        broker = DryBroker(data_api, st)
    else:
        key, sec = E("BINANCE_KEY"), E("BINANCE_SECRET")
        if not key or not sec:
            raise SystemExit("Немає BINANCE_KEY / BINANCE_SECRET у середовищі")
        broker = LiveBroker(Api(TEST_URL if MODE == "testnet" else LIVE_URL, key, sec))
    send, poll = make_tg()
    pub = Publisher()
    bot = Bot(data_api, broker, st, send)
    broker.check()
    send("▶️ Бот запущено. " + bot.status())
    if pe:
        log("попередній запуск:", pe)                                 # лише в журнал (status.json), без повідомлення в Telegram
    threading.Thread(target=SpikeWatch(Api(LIVE_URL), bot).run, daemon=True, name="sq").start()   # шорт сплесків: стежить завжди, торгує лише після /sqz
    t_upd, told, t_beat = 0, False, 0.0
    while True:
        try:
            if time.time() - t_beat > 60:
                t_beat = time.time(); beat()
            for c in poll():
                bot.lock.acquire()
                try:
                    command(c, st, bot, send)
                finally:
                    bot.lock.release()
                bot.save()
            hour = now() // 3600_000
            if hour != st["last_scan"] and 1 <= time.gmtime().tm_min < 12:      # лише на початку години, поки ціна сигналу свіжа
                st["last_scan"] = hour
                sigs, regime = scan(data_api)
                log("скан:", len(sigs), "сигналів", regime)
                with bot.lock:
                    bot.on_signals(sigs, regime)
                    l1 = list(L1S); bot.on_l1(l1)
                    st["last_l1"] = [{k: g.get(k) for k in ("s", "px", "om", "lo90r", "mp", "liq", "imb2", "dep2oi", "d180", "d365", "btc24", "crowd", "taken", "skip")} for g in l1]
                    if l1:
                        sig_journal([dict(x, tags=["L1"]) for x in st["last_l1"]])
                    st["last_sigs"] = [{k: g.get(k) for k in ("s", "tags", "px", "f", "fint", "r24", "r168", "oi24", "oi6", "oiusd", "imb2", "a5v", "b5v", "taken", "skip")} for g in sigs]
                    sig_journal(st["last_sigs"])
                bot.on_watch(); paper_run(data_api, st, bot.tg); bot.save(); st["dirty"] = True
                if N3["on"] and not (N3T[0] and N3T[0].is_alive()):               # паперові правила WS2 — у фоні, щоб не затримувати супровід живих позицій
                    N3T[0] = threading.Thread(target=n3_job, args=(Api(LIVE_URL), st, bot.lock, bot.tg), kwargs={"live_fn": bot.on_lf, "live_ps": bot.on_ps}, daemon=True, name="n3"); N3T[0].start()
            with bot.lock:
                bot.tick()
            if st.pop("dirty", None):
                with bot.lock:
                    rep = bot.report()
                pub.push(rep)
            if time.time() - t_upd > 600:
                t_upd = time.time()
                if MODE != "dry":
                    broker.a.sync_time()
                if git_update(send) and not told:
                    told = True; send("ℹ️ Є оновлення бота. Щоб поставити: /update")
        except SystemExit:
            raise
        except Exception as e:  # noqa: BLE001
            log("помилка циклу:", type(e).__name__, str(e)[:200])
        time.sleep(20 if MODE == "dry" else 5)


def command(c, st, bot, send):
    """Команда з твого Telegram."""
    if c == "/stop":
        st["paused"] = True; send("⏸ Нових входів не буде. Відкриті позиції лишаються зі стопами й тейками.")
    elif c == "/start":
        st["paused"] = False; send("▶️ Входи дозволено.")
    elif c == "/v2":
        was = st["off"].pop("S1b", None)                                               # повертає шорт v2 після зупинки; якщо просадка досі за межею — бот вимкне його знову
        st["cfg"] = dict(V2); send(("▶️ Шорт v2 знову ввімкнено (зупинка лише за просадкою $%.0f від піку). " % V2_KILL_DD if was else "") + "✅ " + rules_text(st) + ". Діє для нових сигналів; відкриті позиції не змінюються, а лімітки старих сетапів бот зніме до того, як вони наллються. Назад: /v1")
    elif c == "/l1":
        st["l1_on"] = True; st["off"].pop("L1", None)
        send("✅ Лонг L1 увімкнено: по $%.0f, не більше %d одночасно, плече %dx, стоп %d%%, тейк +%d%%, до %d діб%s. Зупиниться сам, якщо просадка від піку закритих угод сягне $%.0f. Вимкнути: /l1off"
             % (L1["usd"], L1["max"], L1["lev"], L1["stop"] * 100, L1["tp"] * 100, L1["hold_h"] // 24,
                " (якщо на кінець строку OI/кап ще від %.0f%% — ще %d діб із тими самими стопом і тейком, один раз)" % (L1["ext_om"] * 100, L1["ext_h"] // 24) if L1["ext_h"] and L1["ext_om"] else "",
                L1["kill_usd"]))
    elif c == "/lf":
        st["lf_on"] = True; st["off"].pop("LF", None)
        send("✅ Лонг LF увімкнено на малі гроші: по $%.0f, не більше %d одночасно, без плеча, стоп %d%%, тейк +%d%%, до %d діб. Сигнали ті самі, що в паперового LF. "
             "Не входить у монети, де монет в обігу за 90 діб стало більше на %.0f%%+. Зупиниться сам, якщо просадка від піку закритих угод сягне $%.0f. Вимкнути: /lfoff"
             % (LF["usd"], LF["max"], LF["stop"] * 100, LF["tp"] * 100, LF["hold_h"] // 24, LF["dil90"] * 100, LF["kill_usd"]))
    elif c == "/ps":
        st["ps_on"] = True; st["off"].pop("PS", None)
        send("✅ Шорт PS увімкнено: по $%.0f, не більше %d одночасно, без плеча, стоп %d%%, тейк %d%%, до %d діб. Сигнали ті самі, що в паперового PS. "
             "Зупиниться сам, якщо просадка від піку закритих угод сягне $%.0f. Вимкнути: /psoff"
             % (PSL["usd"], PSL["max"], PSL["stop"] * 100, PSL["tp"] * 100, PSL["hold_h"] // 24, PSL["kill_usd"]))
    elif c == "/psoff":
        st["ps_on"] = False; send("⏹ Шорт PS вимкнено для нових входів. Відкриті шорти лишаються зі стопами й тейками.")
    elif c == "/lfoff":
        st["lf_on"] = False; send("⏹ Лонг LF вимкнено для нових входів. Відкриті лонги лишаються зі стопами й тейками.")
    elif c == "/l1off":
        st["l1_on"] = False; send("⏹ Лонг L1 вимкнено для нових входів. Відкриті лонги лишаються зі стопами й тейками.")
    elif c == "/sqz":
        st["sq_on"] = True; st["off"].pop("SQ", None)
        send("✅ Шорт сплесків SQ увімкнено: ціна за <= %.1f хв пройшла від +%d%% до +%d%% від закриття години і OI виріс не більше ніж на %d%% -> шорт $%.0f по ринку, "
             "плече 1x, маржа ≈ $%.0f, стоп +%d%%, тейк — повернення до +%d%% від закриття години, до %d діб, не більше %d угод одночасно. "
             "Зупиниться сам після %d угод зі збитком понад 100%% або збитку $%.0f. Вимкнути: /sqzoff"
             % (SQ["fast_min"], (SQ["lo"] - 1) * 100, (SQ["hi"] - 1) * 100, SQ["oi_max"] * 100, SQ["usd"], SQ["usd"] * SQ["margin_x"], SQ["stop"] * 100,
                (SQ["tp_base"] - 1) * 100, SQ["hold_h"] // 24, SQ["max"], SQ["kill_liq"], SQ["kill_usd"]))
    elif c == "/sqzoff":
        st["sq_on"] = False; send("⏹ Шорт сплесків SQ вимкнено для нових входів. Відкриті угоди лишаються зі стопом і тейком.")
    elif c in ("/lev2", "/lev3", "/lev4", "/lev5"):
        st["lev"] = int(c[-1])
        send("✅ Плече нових шортів v2: %dx (застава $%.0f на угоду $%.0f, ліквідація приблизно на +%.0f%%, стоп як і був %.0f%%). "
             "Відкриті позиції й уже виставлені лімітки не змінюються. Лонг L1 (%dx) і шорт сплесків SQ (1x) — без змін."
             % (st["lev"], TRADE_USD / st["lev"], TRADE_USD, 100 / st["lev"] - 2, STOP * 100, L1["lev"]))
    elif c == "/v1":
        st["cfg"] = {}; send("↩️ " + rules_text(st) + ".")
    elif c == "/status":
        send(bot.status())
    elif c == "/watch":
        send(bot.watch_text(st.get("watch") or []))
    elif c == "/paper":
        send(n3_text(st))
    elif c == "/borrowhist":
        if BORROW_T[0] and BORROW_T[0].is_alive():
            send("Збір історії ставок позики вже йде.")
        elif not E("BINANCE_KEY"):
            send("Немає ключа Binance — збір неможливий.")
        else:
            try:
                assets = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "borrow_assets.json")))
            except Exception:  # noqa: BLE001
                assets = []
            api = Api(SPOT_URL, E("BINANCE_KEY"), E("BINANCE_SECRET"))
            try:
                api.dt = int(api.pub("/api/v3/time")["serverTime"]) - now()
            except Exception:  # noqa: BLE001
                pass
            BORROW_T[0] = threading.Thread(target=borrow_hist_job, args=(send, assets, api, Publisher().push), daemon=True, name="borrow"); BORROW_T[0].start()
            send("📚 Почав збирати історію ставок позики по %d монетах (лише читання, торгівлю не чіпає). Займе 1–2 години, напишу, коли буде готово." % len(assets))
    elif c.startswith("/map"):
        cur = {}; send(map_text(bot.api, c[4:].strip(), cur))
        if cur.get("s") and cur.get("oi") and cur["s"] not in MHIST_T:                     # схожі моменти цієї монети — у фоні, окремим повідомленням
            MHIST_T[cur["s"]] = threading.Thread(target=analog_job, args=(cur["s"], cur, send), daemon=True, name="analog"); MHIST_T[cur["s"]].start()
    elif c == "/update":
        r = git_update(send, force=True)                             # якщо оновлення є — процес завершується всередині й сюди не доходить
        send("Оновлень немає." if r is False else "Не вдалося звʼязатися з GitHub. Спробуй /update ще раз за хвилину.")


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except BaseException as e:  # noqa: BLE001 — причина для наступного запуску; сам виняток іде далі, як і раніше
        note_exit("помилка %s: %s" % (type(e).__name__, str(e)[:300])); raise
