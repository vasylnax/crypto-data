"""DLX (HYPOTHESES.md, 26.12.2026): оголошення Binance про зняття безстрокових контрактів USDⓈ-M, ціни (5 хв) і фандинг знятих монет
від оголошення до кінця торгів, годинні ціни й фандинг випадкових контрольних монет на ті самі дні.
Запуск лише з GitHub Actions: архів оголошень і data.binance.vision доступні звідти. Ключів не потребує.
Вихід: /tmp/dlx/ann.json.gz (статті), k5.json.gz (зняті монети), ctl.json.gz (контроль)."""
import csv, gzip, io, json, os, random, re, sys, time, urllib.error, urllib.request, zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

OUT = "/tmp/dlx"; os.makedirs(OUT, exist_ok=True)
H = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) crypto-data research", "Accept": "application/json", "Accept-Language": "en-US,en;q=0.9", "clienttype": "web", "lang": "en"}
B = "https://www.binance.com/bapi/"
LISTS = [B + "apex/v1/public/apex/cms/article/list/query?type=1&pageNo=%d&pageSize=%d&catalogId=%d",
         B + "composite/v1/public/cms/article/list/query?type=1&pageNo=%d&pageSize=%d&catalogId=%d"]
DETS = [B + "apex/v1/public/apex/cms/article/detail/query?articleCode=%s",
        B + "composite/v1/public/cms/article/detail/query?articleCode=%s"]
FUT = "https://data.binance.vision/data/futures/um"
S3 = "https://s3-ap-northeast-1.amazonaws.com/data.binance.vision"
FROM_MS = int(os.environ.get("DLX_FROM_MS", "1696118400000"))          # 01.10.2023
P_DEL = re.compile(r"delist", re.I); P_FUT = re.compile(r"futures|perpetual|contract|usd.{0,3}-m", re.I)
P_SYM = re.compile(r"(?<![A-Za-z0-9])([A-Z0-9]{1,20}USDT)(?![A-Za-z0-9])")
SKIP = {"BTCUSDT", "ETHUSDT", "USDCUSDT", "BTCDOMUSDT", "FDUSDUSDT", "TUSDUSDT", "USDPUSDT", "EURUSDT"}
DAYS_AFTER, N_CTL = 21, 10


def get(u, timeout=40):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()[:300]
    except Exception as e:  # noqa: BLE001
        return -1, str(e)[:200].encode()


def fetch(url, timeout=40, tries=3):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 crypto-data"}), timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            time.sleep(1 + i)
        except Exception:  # noqa: BLE001
            time.sleep(1 + i)
    return None


def csv_rows(zbytes):
    if not zbytes:
        return []
    try:
        z = zipfile.ZipFile(io.BytesIO(zbytes)); txt = z.read(z.namelist()[0]).decode()
    except Exception:  # noqa: BLE001
        return []
    rows = list(csv.reader(io.StringIO(txt)))
    if rows and not rows[0][0][:1].isdigit():
        rows = rows[1:]
    return rows


def arts(j):
    d = (j or {}).get("data") or {}
    for c in d.get("catalogs") or []:
        for a in c.get("articles") or []:
            yield a
    for a in d.get("articles") or []:
        yield a


def scan():
    lst = None
    for u in LISTS:
        st, b = get(u % (1, 20, 161))
        try:
            if list(arts(json.loads(b))):
                lst = u; break
        except Exception:  # noqa: BLE001
            pass
    if not lst:
        print("архів оголошень недоступний звідси — зупиняюсь", flush=True); return None, None
    found, titles = {}, []
    for cat in (161, 49):
        seen = 0; t_min = None
        for p in range(1, 1500):
            A = None
            for k in range(5):
                st, b = get(lst % (p, 50, cat))
                try:
                    A = list(arts(json.loads(b))); break
                except Exception:  # noqa: BLE001
                    A = None; time.sleep(5 + 10 * k)
            if not A:
                print("каталог", cat, "кінець списку на сторінці", p, "status", st, flush=True); break
            seen += len(A)
            for a in A:
                rd = a.get("releaseDate") or 0; t_min = rd if t_min is None else min(t_min, rd); ti = a.get("title") or ""
                if P_DEL.search(ti) and rd >= FROM_MS:
                    titles.append([a.get("code"), rd, cat, ti])
                    if P_FUT.search(ti):
                        found[a["code"]] = {"code": a["code"], "title": ti, "t": rd, "cat": cat}
            if p % 20 == 0:
                print("каталог", cat, "сторінка", p, "переглянуто", seen, "знайдено", len(found), "найстаріша", time.strftime("%Y-%m-%d", time.gmtime((t_min or 0) / 1000)), flush=True)
            if t_min and t_min < FROM_MS:
                break
            time.sleep(0.6)
        print("каталог", cat, "переглянуто", seen, "ф'ючерсних оголошень про зняття", len(found), "усіх назв із delist", len(titles), flush=True)
    det = None
    if found:
        for dv in DETS:
            st, b = get(dv % next(iter(found)))
            try:
                if json.loads(b).get("data"):
                    det = dv; break
            except Exception:  # noqa: BLE001
                pass
    bad = 0
    for i, (c, a) in enumerate(sorted(found.items(), key=lambda kv: kv[1]["t"])):
        a["body"] = ""
        for k in range(4):
            if not det:
                break
            st, b = get(det % c)
            try:
                d = json.loads(b).get("data") or {}
                a["body"] = d.get("body") or d.get("content") or ""; a["pub"] = d.get("publishDate") or d.get("releaseDate")
                if a["body"]:
                    break
            except Exception:  # noqa: BLE001
                pass
            time.sleep(4 + 6 * k)
        bad += not a["body"]
        if i % 25 == 0:
            print("текст", i, "із", len(found), "без тексту", bad, flush=True)
        time.sleep(0.4)
    return found, titles


def universe():
    out, marker, pre = [], "", "data/futures/um/daily/klines/"
    for _ in range(30):
        raw = fetch(S3 + "?delimiter=/&prefix=" + pre + ("&marker=" + marker if marker else ""))
        if not raw:
            break
        txt = raw.decode()
        out += re.findall(r"<Prefix>" + pre + r"([A-Z0-9]+)/</Prefix>", txt)
        m = re.search(r"<NextMarker>([^<]+)</NextMarker>", txt)
        if "<IsTruncated>true" not in txt or not m:
            break
        marker = urllib.request.quote(m.group(1), safe="")
    return sorted({s for s in out if s.endswith("USDT")})


def tradfi():
    try:
        txt = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "research", "st_lib.py"), encoding="utf-8").read()
        seg = txt[txt.index("_T1 ="):txt.index("TRADFI =")]
        return {s + "USDT" for s in re.findall(r"[A-Z0-9]{2,}", seg) if s not in ("T1", "T2")}
    except Exception:  # noqa: BLE001
        return set()


def days(t0_ms, before, after):
    d0 = datetime.fromtimestamp(t0_ms / 1000, timezone.utc).date()
    return [(d0 + timedelta(days=i)).isoformat() for i in range(-before, after + 1)]


def klines(sym, itv, dlist):
    def one(d):
        return [[int(r[0]) // 1000, float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[7])] for r in csv_rows(fetch("%s/daily/klines/%s/%s/%s-%s-%s.zip" % (FUT, sym, itv, sym, itv, d))) if len(r) > 7]
    out = []
    for d in dlist:
        out += one(d)
    return out


def funding(sym, months):
    out = []
    for m in months:
        for r in csv_rows(fetch("%s/monthly/fundingRate/%s/%s-fundingRate-%s.zip" % (FUT, sym, sym, m))):
            try:
                out.append([int(r[0]) // 1000, float(r[2])])
            except Exception:  # noqa: BLE001
                pass
    return out


def months_of(dlist):
    return sorted({d[:7] for d in dlist})


def main():
    found, titles = scan()
    if found is None:
        return 2
    ev = []                                                              # (code, t0, sym)
    for c, a in found.items():
        syms = sorted(set(P_SYM.findall(a["title"])))
        a["src"] = "title"
        if not syms:
            syms = sorted(set(P_SYM.findall(re.sub(r"\\u[0-9a-fA-F]{4}", " ", a["body"] or "")))); a["src"] = "body"
        a["syms"] = [s for s in syms if s not in SKIP]
        for s in a["syms"]:
            ev.append((c, a["t"], s))
    json.dump({"arts": list(found.values()), "titles": titles, "made": int(time.time())}, gzip.open(OUT + "/ann.json.gz", "wt"), ensure_ascii=False)
    print("оголошень", len(found), "пар (оголошення, монета)", len(ev), "різних монет", len({e[2] for e in ev}), flush=True)
    for a in sorted(found.values(), key=lambda x: x["t"])[-12:]:
        print("  ", time.strftime("%Y-%m-%d %H:%M", time.gmtime(a["t"] / 1000)), a["src"], a["syms"][:8], "|", a["title"][:110], flush=True)

    def job(e):
        c, t0, s = e; dl = days(t0, 2, DAYS_AFTER)
        return s, c, {"t0": t0, "k": klines(s, "5m", dl), "f": funding(s, months_of(dl))}
    k5 = {}
    with ThreadPoolExecutor(16) as ex:
        for i, (s, c, d) in enumerate(ex.map(job, ev)):
            k5.setdefault(s, {})[c] = d
            if i % 40 == 0:
                print("зняті монети", i, "із", len(ev), s, "свічок", len(d["k"]), "фандинг", len(d["f"]), flush=True)
    json.dump(k5, gzip.open(OUT + "/k5.json.gz", "wt"))
    print("k5: монет", len(k5), "із даними", sum(1 for v in k5.values() if any(x["k"] for x in v.values())), flush=True)

    tf = tradfi()
    uni = [s for s in universe() if s not in SKIP and s not in tf and s not in k5]
    print("всесвіт для контролю", len(uni), flush=True)
    jobs = []
    for c, a in found.items():
        if not a["syms"] or not uni:
            continue
        rng = random.Random(c); pick = rng.sample(uni, min(N_CTL, len(uni)))
        for s in pick:
            jobs.append((c, a["t"], s))

    def cjob(e):
        c, t0, s = e; dl = days(t0, 0, DAYS_AFTER)
        return c, s, {"k": klines(s, "1h", dl), "f": funding(s, months_of(dl))}
    ctl = {}
    with ThreadPoolExecutor(16) as ex:
        for i, (c, s, d) in enumerate(ex.map(cjob, jobs)):
            if d["k"]:
                ctl.setdefault(c, {})[s] = d
            if i % 100 == 0:
                print("контроль", i, "із", len(jobs), flush=True)
    json.dump(ctl, gzip.open(OUT + "/ctl.json.gz", "wt"))
    print("контроль: оголошень", len(ctl), "монет із даними", sum(len(v) for v in ctl.values()), flush=True)
    for f in ("ann.json.gz", "k5.json.gz", "ctl.json.gz"):
        print(f, os.path.getsize(OUT + "/" + f), "байтів")
    return 0


if __name__ == "__main__":
    sys.exit(main())
