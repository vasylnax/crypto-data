"""HOLD для BNB Chain, шлях 2: найбільші власники токена на задані дати, відновлені з журналу переказів (подія Transfer)
через звичайний архівний вузол NodeReal (eth_getLogs, 50 CU за запит, вікно < 50,000 блоків). Ключ — лише в секреті NODEREAL_KEY.
Готовий сервіс NodeReal «Historical Token Holder» приймає завдання, але файл з результатом не віддає (403 на їхньому сховищі), тому рахуємо самі.

Як працює: монети поділено на частини (research/replay/nr_shards.json). Частина читає ВСІ перекази своїх монет одним проходом від появи
першого контракту до останньої потрібної дати, тримає залишки кожної адреси й на потрібних блоках записує 100 найбільших власників.
Потрібні блоки: 1-ше число кожного місяця (ключ «РРММ»), щопонеділка (ключ «wРРРР-ММ-ДД») і кінець доби перед сигналами L1
(ключ — дата «РРРР-ММ-ДД», поле extra у gr_tokens.json).
Стан між запусками (позиція, залишки, готові знімки) лежить у /tmp/nr_state/state.pkl — його зберігає кеш GitHub Actions.
Вихід: /tmp/nr/nrl_<частина>.json.gz {SYM: {ключ: {"blk", "n" власників, "sup" сума залишків, "top": [[адреса12, частка], …до 100],
"ts" і "b1" — звірка з вузлом на частині знімків}}, "_meta": {...}} → гілка bt-nrl-<частина>."""
import bisect, calendar, collections, gzip, heapq, json, os, pickle, sys, threading, time, urllib.error, urllib.request, zlib
from concurrent.futures import ThreadPoolExecutor

KEY = (os.environ.get("NODEREAL_KEY") or "").strip()
if "/" in KEY:
    KEY = [p for p in KEY.rstrip("/").split("/") if p][-1]
URL = "https://bsc-mainnet.nodereal.io/v1/" + KEY
TR = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
SHARD = int(os.environ.get("NR_SHARD") or 0)
OUT = "/tmp/nr"; SDIR = "/tmp/nr_state"; SFN = SDIR + "/state.pkl"
MINUTES = float(os.environ.get("NR_MINUTES") or 315); MAX_REQ = int(os.environ.get("NR_MAXREQ") or 12000)
GAP0 = float(os.environ.get("NR_GAP") or 2.0); GAP_MIN = float(os.environ.get("NR_GAPMIN") or 0.8); GAP_MAX = 8.0
TGT = int(os.environ.get("NR_TGT") or 12000); W_MAX = 49_999; NPAR = int(os.environ.get("NR_NPAR") or 8)


class Quota(Exception):
    pass


class Stop(Exception):
    """Час або ліміт запитів вийшов посеред вікна: вікно не застосовано, стан цілий."""


class Net:
    """Виклики вузла зі спільною паузою між запитами: пауза росте на 429 і повільно спадає, поки їх немає."""

    def __init__(self):
        self.lock = threading.Lock(); self.t_next = 0.0; self.gap = GAP0; self.req = 0; self.clean = 0; self.n429 = 0
        self.deadline = None; self.req_max = None; self.slow = []; self.bytes = 0; self.errs = {}

    def _wait(self):
        with self.lock:
            now = time.time(); w = self.t_next - now; self.t_next = max(now, self.t_next) + self.gap; self.req += 1
        if w > 0:
            time.sleep(w)

    def call(self, method, params, timeout=100):
        last = ""
        for k in range(4):
            if (self.deadline and time.time() > self.deadline) or (self.req_max and self.req >= self.req_max):
                raise Stop()
            self._wait(); t0 = time.time()
            try:
                req = urllib.request.Request(URL, json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode(),
                                             {"Content-Type": "application/json", "User-Agent": "Mozilla/5.0 crypto-data", "Accept-Encoding": "gzip"})
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    raw = r.read(); self.bytes += len(raw)
                    if r.headers.get("Content-Encoding") == "gzip" or raw[:2] == b"\x1f\x8b":
                        raw = zlib.decompress(raw, 31)
                if time.time() - t0 > 30:
                    self.slow.append((method, round(time.time() - t0), len(raw)))
                d = json.loads(raw)
                if d.get("error"):
                    e = str(d["error"])[:200]
                    self.errs[method + ": " + e[:110]] = self.errs.get(method + ": " + e[:110], 0) + 1
                    if "ran out" in e.lower():
                        raise Quota(e)
                    if "-32005" in e and any(x in e.lower() for x in ("per second", "capacity", "rate", "too many", "total limit")):
                        self._slow(k); last = e; continue
                    return None, e
                with self.lock:
                    self.clean += 1
                    if self.clean % 10 == 0:
                        self.gap = max(GAP_MIN, self.gap * 0.97)
                return d.get("result"), ""
            except (Quota, Stop):
                raise
            except urllib.error.HTTPError as e:
                body = e.read()[:200].decode("utf-8", "replace"); self.errs["%s: HTTP %d %s" % (method, e.code, body[:90])] = self.errs.get("%s: HTTP %d %s" % (method, e.code, body[:90]), 0) + 1
                if "ran out" in body.lower():
                    raise Quota(body)
                if e.code == 429:
                    self._slow(k); last = "HTTP 429 " + body[:80]; continue
                if e.code >= 500:
                    last = "HTTP %d" % e.code; time.sleep(3 + 2 * k); continue
                return None, "HTTP %d %s" % (e.code, body)
            except Exception as e:  # noqa: BLE001
                last = repr(e)[:140].replace(KEY, "***") if KEY else repr(e)[:140]; time.sleep(2 + 2 * k)
                if "timed out" in last and method == "eth_getLogs":
                    return None, "довго: " + last            # вікно завелике для вузла — хай ділиться
        return None, "не вдалося: " + last

    def _slow(self, k):
        with self.lock:
            self.gap = min(GAP_MAX, self.gap * 1.08); self.n429 += 1
        time.sleep(2 + 2 * k)


def tbl_blk(bs, ts, t):
    """Блок за часом: лінійно між точками таблиці (крок 200,000 блоків)."""
    i = bisect.bisect_left(ts, t)
    if i <= 0:
        return bs[0]
    if i >= len(ts):
        return bs[-1]
    return int(bs[i - 1] + (bs[i] - bs[i - 1]) * (t - ts[i - 1]) / max(1, ts[i] - ts[i - 1]))


def plan(G, bs, ts, t_last=None):
    """Для кожної монети: {ключ знімка: блок}. Знімок — стан ПІСЛЯ цього блока.
    «РРММ» — стан на 00:00 UTC 1-го числа (від 11.2023 до 12.2026); «wРРРР-ММ-ДД» — на 00:00 UTC понеділка (щотижня);
    «РРРР-ММ-ДД» — на кінець цієї доби (дати перед сигналами L1). Знімки, що припадають на час до появи контракту, просто порожні."""
    t_last = t_last or calendar.timegm((2026, 12, 7, 0, 0, 0)); P = {}
    for g in G:
        S = {}; y, m = 2023, 11
        while (y, m) <= (2026, 12):
            S["%02d%02d" % (y % 100, m)] = tbl_blk(bs, ts, calendar.timegm((y, m, 1, 0, 0, 0))) - 1; m += 1
            if m > 12:
                y, m = y + 1, 1
        t = calendar.timegm((2023, 10, 30, 0, 0, 0))        # понеділок
        while t <= t_last:
            S["w" + time.strftime("%Y-%m-%d", time.gmtime(t))] = tbl_blk(bs, ts, t) - 1; t += 7 * 86400
        for d in g.get("extra") or []:
            yy, mm, dd = (int(v) for v in d.split("-")); S[d] = tbl_blk(bs, ts, calendar.timegm((yy, mm, dd, 0, 0, 0)) + 86400) - 1
        P[g["s"]] = S
    return P


def apply_logs(logs, BAL, A2S):
    n = 0
    for lg in logs:
        tp = lg.get("topics") or ()
        if len(tp) != 3:                                    # у переказі ERC-20 рівно три теми; чотири — це NFT
            continue
        d = BAL.get(A2S.get(lg["address"].lower()))
        if d is None:
            continue
        try:
            x = lg.get("data") or "0x"; v = int(x[2:66], 16) if len(x) > 2 else 0; a = int(tp[1], 16); b = int(tp[2], 16)
        except ValueError:
            continue
        if v == 0:
            continue
        n += 1
        if a == b:
            continue
        r = d.get(a, 0) - v
        if r:
            d[a] = r
        else:
            del d[a]
        r = d.get(b, 0) + v
        if r:
            d[b] = r
        else:
            del d[b]
    return n


def snapshot(d, blk):
    it = [(v, k) for k, v in d.items() if v > 0 and k != 0]; sup = float(sum(v for v, _ in it)) or 1.0
    top = heapq.nlargest(100, it)
    return {"blk": blk, "n": len(it), "sup": sup, "top": [["0x" + format(k, "040x")[:10], round(v / sup, 7)] for v, k in top]}, (top[0] if top else None)


def run(net, toks, P, st, t_end, max_req, log=print, npar=NPAR, check=True):
    """toks: [{"s", "addr", "dep"}]; P: {sym: {ключ: блок}}; st — стан (змінюється на місці). Повертає True, коли все зібрано."""
    A2S = {t["addr"].lower(): t["s"] for t in toks}; BAL = st["bal"]; OUTD = st["out"]
    for t in toks:
        BAL.setdefault(t["s"], {}); OUTD.setdefault(t["s"], {})
    by_blk = collections.defaultdict(list); DEP = {t["s"]: t["dep"] for t in toks}
    for s in A2S.values():
        for k, b in P[s].items():
            if k in OUTD[s]:
                continue
            if b < DEP[s]:                                  # контракту ще не існувало — порожній знімок без читання
                OUTD[s][k] = {"blk": b, "n": 0, "sup": 0.0, "top": []}
            else:
                by_blk[b].append((s, k))
    if not by_blk:
        return True
    BND = sorted(by_blk); END = BND[-1]; deps = sorted((t["dep"], t["addr"].lower()) for t in toks)
    last_need = {s: max([b for k, b in P[s].items() if k not in OUTD[s]] or [0]) for s in A2S.values()}      # далі цього блока монета вже не потрібна
    S2A = {s: a for a, s in A2S.items()}
    if st.get("pos") is None:
        st["pos"] = deps[0][0]
    W = st.get("W") or 5_000; pos = st["pos"]; nxt = pos; pending = collections.deque(); req0 = net.req; t_log = time.time(); done_snap = 0; quota = [None]; chk_fail = [0]; nfail = [0]; t_start = time.time(); logs0 = st.get("logs", 0)
    lost = [(s, k) for b_ in BND if b_ < pos for s, k in by_blk[b_]]
    if lost:                                                # знімок, блок якого вже позаду (збій між обробкою вікна і записом) — відновити не можна, позначаємо
        log("пропущені знімки (блок уже пройдено): %d, напр. %s" % (len(lost), lost[:3]))
        for s, k in lost:
            OUTD[s][k] = {"err": "пропущено"}
        for b_ in [x for x in BND if x < pos]:
            del by_blk[b_]
        BND = sorted(by_blk)
        if not BND:
            return True
        END = BND[-1]

    def addrs(f, t):
        return [a for dp, a in deps if dp <= t and last_need[A2S[a]] >= f]

    def fetch(f, t, A):
        if not A:
            return [], ""
        return net.call("eth_getLogs", [{"address": A, "topics": [TR], "fromBlock": hex(f), "toBlock": hex(t)}])

    def emit(b):
        nonlocal done_snap
        for s, k in by_blk[b]:
            rec, top1 = snapshot(BAL[s], b); n_done = len(OUTD[s]); OUTD[s][k] = rec; done_snap += 1
            if b == last_need[s]:
                BAL[s] = {}                                 # монета закінчена — залишки більше не потрібні
            if check and top1 and not quota[0] and chk_fail[0] < 3 and (n_done % 12 == 0 or b == last_need[s]):     # звірка з вузлом: емісія і залишок найбільшого власника на цьому блоці
                try:
                    r, _ = net.call("eth_call", [{"to": S2A[s], "data": "0x18160ddd"}, hex(b)])
                    if isinstance(r, str) and len(r) > 2:
                        rec["ts"] = float(int(r, 16)); chk_fail[0] = 0
                    else:
                        chk_fail[0] += 1; continue
                    r, _ = net.call("eth_call", [{"to": S2A[s], "data": "0x70a08231" + format(top1[1], "064x")}, hex(b)])
                    if isinstance(r, str) and len(r) > 2:
                        rec["b1"] = round(int(r, 16) / top1[0], 5)
                except Quota as e:
                    quota[0] = e
                except Exception:  # noqa: BLE001
                    pass

    if hasattr(net, "deadline"):
        net.deadline = t_end + 60; net.req_max = req0 + max_req + 40
    shown = 0
    with ThreadPoolExecutor(max_workers=npar) as pool:
        try:
            while pos <= END:
                if time.time() > t_end or net.req - req0 >= max_req:
                    log("зупинка: %s" % ("час вийшов" if time.time() > t_end else "ліміт запитів на запуск")); break
                while len(pending) < npar and nxt <= END:
                    i = bisect.bisect_left(BND, nxt); t = min(nxt + W - 1, BND[i]); A = addrs(nxt, t)
                    if not A:                               # у цьому проміжку жодна монета ще не існує або вже не потрібна — до найближчої межі без запиту
                        t = BND[i]
                        nd = [dp for dp, a in deps if dp > nxt and last_need[A2S[a]] >= nxt]
                        if nd and min(nd) - 1 < t:
                            t = max(nxt, min(nd) - 1)
                    pending.append((nxt, t, A, pool.submit(fetch, nxt, t, A))); nxt = t + 1
                f, t, A, fut = pending.popleft(); r, e = fut.result()
                if shown < 12 and A:
                    shown += 1; log("вікно %d…%d (%d блоків, монет %d): %s; пауза %.2f с, запитів %d" % (f, t, t - f + 1, len(A), ("записів %d" % len(r)) if r is not None else "ВІДМОВА " + e[:120], net.gap, net.req - req0))
                if r is None:                               # вікно не віддали — ділимо на чверті й ставимо їх у голову черги (читаються паралельно, обробляються по порядку)
                    span = t - f + 1; nfail[0] += 1
                    if "exceeds the limit" in e:            # понад 50,000 записів у відповіді: сплеск — різко звужуємо вікно
                        W = max(50, span // 8); st["tgt"] = max(5_000, int(st.get("tgt", TGT) * 0.9))
                    elif "не вдалося" not in e:             # вузол не встиг (timeout) — обмежуємо ширину вікна, межа потім повільно відновлюється
                        W = max(50, span // 4); st["wcap"] = max(500, span // 2); st["tgt"] = max(5_000, int(st.get("tgt", TGT) * 0.9))
                    if nfail[0] <= 10 or nfail[0] % 100 == 0:
                        log("відмова №%d вікна %d…%d (%s): ціль %d записів, межа вікна %d" % (nfail[0], f, t, e[:70], st.get("tgt", TGT), st.get("wcap", W_MAX)))
                    if span == 1:                           # один блок: повторюємо кілька разів, далі здаємось
                        for k in range(5):
                            time.sleep(0 if not hasattr(net, "deadline") else 5 + 5 * k); r, e = fetch(f, t, A)
                            if r is not None:
                                break
                        if r is None:
                            raise RuntimeError("блок %d не читається: %s" % (f, e[:120]))
                    else:
                        parts = 4 if span >= 4 else 2; step = span // parts; subs = []; a = f
                        for i in range(parts):
                            b = t if i == parts - 1 else a + step - 1
                            subs.append((a, b, A, pool.submit(fetch, a, b, A))); a = b + 1
                        pending.extendleft(reversed(subs)); continue
                elif A:
                    st["wcap"] = min(W_MAX, int(st.get("wcap", W_MAX) * 1.03) + 1); st["tgt"] = min(TGT, int(st.get("tgt", TGT) * 1.01) + 1)
                n = apply_logs(r, BAL, A2S); st["logs"] = st.get("logs", 0) + n; pos = t + 1; st["pos"] = pos
                if t in by_blk:
                    emit(t)
                    if quota[0]:
                        raise quota[0]
                if A:
                    tg = st.get("tgt", TGT); span = t - f + 1; w_new = int(tg * span / max(len(r), tg * span / W_MAX))
                    W = w_new if w_new < W else min(w_new, int(W * 1.5) + 1)      # звужуємо одразу, розширюємо поступово
                    W = max(50, min(W_MAX, st.get("wcap", W_MAX), W))
                st["W"] = W
                if time.time() - t_log > (60 if time.time() - t_start < 600 else 300):
                    t_log = time.time()
                    log("блок %d із %d (%.1f%%), вікно %d, пауза %.2f с, запитів %d (гальмувань: %d), переказів %s (%.0f за с), знімків %d, адрес у пам'яті %s, відмови %s" % (
                        pos, END, 100 * (pos - deps[0][0]) / max(1, END - deps[0][0]), W, net.gap, net.req - req0, net.n429, format(st["logs"], ","), (st["logs"] - logs0) / max(1, time.time() - t_start), done_snap,
                        format(sum(len(v) for v in BAL.values()), ","), sorted(getattr(net, "errs", {}).items(), key=lambda x: -x[1])[:3]))
        except Stop:
            log("зупинка посеред вікна: час або ліміт запитів (стан цілий, вікно буде прочитано наступного разу)")
        finally:
            for _, _, _, fu in pending:
                fu.cancel()
            if hasattr(net, "deadline"):
                net.deadline = time.time() - 1            # потоки, що ще чекають своєї черги, не шлють нових запитів
            st["req"] = st.get("req", 0) + net.req - req0
    return st["pos"] > END


def save_out(st, toks, fn, done):
    o = {s: v for s, v in st["out"].items()}
    o["_meta"] = {"shard": SHARD, "pos": st.get("pos"), "req": st.get("req", 0), "logs": st.get("logs", 0), "done": bool(done), "tok": [t["s"] for t in toks], "t": int(time.time())}
    json.dump(o, gzip.open(fn + ".tmp", "wt")); os.replace(fn + ".tmp", fn)


def flog(*a):
    msg = time.strftime("%H:%M:%S ", time.gmtime()) + " ".join(str(x) for x in a); print(msg, flush=True)
    try:
        open("%s/log_%d.txt" % (OUT, SHARD), "a").write(msg + "\n")
    except OSError:
        pass


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True); os.makedirs(SDIR, exist_ok=True)
    if not KEY:
        flog("немає секрету NODEREAL_KEY"); sys.exit(1)
    G = {g["s"]: g for g in json.load(open("research/replay/gr_tokens.json")) if g["chain"] == "bsc-mainnet"}
    SH = json.load(open("research/replay/nr_shards.json")); EST = json.load(open("research/replay/nr_est.json")); B = json.load(open("research/replay/bsc_blocks.json"))
    if SHARD >= len(SH["shards"]):
        flog("такої частини немає"); sys.exit(0)
    syms = SH["shards"][SHARD]; toks = [{"s": s, "addr": G[s]["addr"], "dep": max(1, EST[s]["dep"] - 4_100)} for s in syms]       # запас 4,100 блоків: появу контракту шукали з точністю 4,000
    P = plan([G[s] for s in syms], B["bs"], B["ts"]); t_end = time.time() + MINUTES * 60
    st = {"v": 1, "tok": syms, "pos": None, "W": None, "bal": {}, "out": {}, "req": 0, "logs": 0}
    if os.path.exists(SFN):
        try:
            old = pickle.load(open(SFN, "rb"))
            if old.get("v") == 1 and old.get("tok") == syms:
                st = old; flog("стан відновлено: блок %s, запитів %d, переказів %s, знімків %d" % (st["pos"], st["req"], format(st["logs"], ","), sum(len(v) for v in st["out"].values())))
            else:
                flog("стан від іншого складу монет — починаю спочатку")
        except Exception as e:  # noqa: BLE001
            flog("стан не читається (%s) — починаю спочатку" % repr(e)[:80])
    need = sum(len(v) for v in P.values()); flog("частина %d: монет %d, знімків у плані %d, оцінка переказів %s" % (SHARD, len(syms), need, format(sum(EST[s]["est"] for s in syms), ",")))
    net = Net(); done = False; code = 0
    try:
        done = run(net, toks, P, st, t_end, MAX_REQ, log=flog)
    except Quota as e:
        flog("місячний запас CU вичерпано:", str(e)[:120])
    except Exception as e:  # noqa: BLE001
        flog("помилка:", repr(e)[:300].replace(KEY, "***")); code = 1
    t0 = time.time(); pickle.dump(st, open(SFN + ".tmp", "wb"), protocol=5); os.replace(SFN + ".tmp", SFN)
    save_out(st, toks, "%s/nrl_%d.json.gz" % (OUT, SHARD), done)
    flog("повільні відповіді (>30 с): %d, напр. %s; отримано %.0f МБ; відмови вузла: %s" % (len(net.slow), net.slow[:5], net.bytes / 1e6, sorted(net.errs.items(), key=lambda x: -x[1])[:6]))
    flog("%s: блок %s, знімків %d із %d, запитів за весь час %d (≈ %s CU), переказів %s, пауза %.2f с, 429: %d; стан %.0f МБ, збережено за %.0f с" % (
        "ГОТОВО" if done else "не закінчено", st["pos"], sum(len(v) for v in st["out"].values()), need, st["req"], format(st["req"] * 50, ","), format(st["logs"], ","), net.gap, net.n429,
        os.path.getsize(SFN) / 1e6, time.time() - t0))
    sys.exit(code)
