"""Оголошення Binance «Leverage & Margin Tiers» (зміни плеча й лімітів позицій по монетах) — публічний архів оголошень.
Режими: probe — чи доступний архів звідси (без обходу блокувань: якщо ні — зупиняємось);
        run   — список статей за назвою + текст кожної → /tmp/ann/ann.json.gz (сирий текст, розбір окремо).
Ключів не потребує."""
import gzip, json, os, re, sys, time, urllib.parse, urllib.request

OUT = "/tmp/ann"; os.makedirs(OUT, exist_ok=True)
H = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) crypto-data research", "Accept": "application/json", "Accept-Language": "en-US,en;q=0.9", "clienttype": "web", "lang": "en"}
B = "https://www.binance.com/bapi/"
LISTS = [B + "apex/v1/public/apex/cms/article/list/query?type=1&pageNo=%d&pageSize=%d&catalogId=%d",
         B + "composite/v1/public/cms/article/list/query?type=1&pageNo=%d&pageSize=%d&catalogId=%d"]
DETS = [B + "apex/v1/public/apex/cms/article/detail/query?articleCode=%s",
        B + "composite/v1/public/cms/article/detail/query?articleCode=%s"]
PAT = re.compile(r"margin tier|leverage (&|and) margin|leverage and margin", re.I)


def get(u, timeout=40):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()[:300]
    except Exception as e:  # noqa: BLE001
        return -1, str(e)[:200].encode()


def arts(j):
    d = (j or {}).get("data") or {}
    for c in d.get("catalogs") or []:
        for a in c.get("articles") or []:
            yield a
    for a in d.get("articles") or []:
        yield a


def probe():
    for u in LISTS:
        for cat in (49, 48, 161):
            st, b = get(u % (1, 20, cat))
            try:
                j = json.loads(b); A = list(arts(j)); tot = ((j.get("data") or {}).get("catalogs") or [{}])[0].get("total")
                print("LIST", u.split("/bapi/")[1][:22], "cat", cat, "status", st, "статей", len(A), "усього", tot, "ключі", sorted(A[0].keys()) if A else None, flush=True)
                if A:
                    code = A[0].get("code")
                    for dv in DETS:
                        s2, b2 = get(dv % code)
                        try:
                            dj = json.loads(b2).get("data") or {}
                            print("  DET", dv.split("/bapi/")[1][:22], "status", s2, "ключі", sorted(dj.keys())[:14], "довжина тексту", len(json.dumps(dj)), flush=True)
                        except Exception as e:  # noqa: BLE001
                            print("  DET", s2, "не JSON", len(b2), str(e)[:60])
            except Exception as e:  # noqa: BLE001
                print("LIST", u.split("/bapi/")[1][:22], "cat", cat, "status", st, "не JSON, байтів", len(b), str(e)[:60], flush=True)
            time.sleep(1.5)


def run():
    lst = det = None
    for u in LISTS:
        st, b = get(u % (1, 20, 49))
        try:
            if list(arts(json.loads(b))): lst = u; break
        except Exception:  # noqa: BLE001
            pass
    if not lst: print("архів недоступний звідси — зупиняюсь"); return 2
    found = {}; seen = 0; t_min = None; stop = int(os.environ.get("ANN_FROM_MS", "1690000000000"))
    for cat in (49,):
        for p in range(1, 2000):
            for k in range(5):
                st, b = get(lst % (p, 50, cat))
                try: A = list(arts(json.loads(b))); break
                except Exception:  # noqa: BLE001
                    A = None; time.sleep(5 + 10 * k)
            if not A: print("кінець списку на сторінці", p, "status", st); break
            seen += len(A)
            for a in A:
                rd = a.get("releaseDate") or 0; t_min = rd if t_min is None else min(t_min, rd)
                if PAT.search(a.get("title") or ""): found[a["code"]] = {"code": a["code"], "title": a.get("title"), "t": rd, "id": a.get("id")}
            if p % 20 == 0: print("сторінка", p, "переглянуто", seen, "знайдено", len(found), "найстаріша", time.strftime("%Y-%m-%d", time.gmtime((t_min or 0) / 1000)), flush=True)
            if t_min and t_min < stop: break
            time.sleep(0.7)
    print("усього переглянуто", seen, "знайдено", len(found), flush=True)
    for dv in DETS:
        st, b = get(dv % next(iter(found)))
        try:
            if (json.loads(b).get("data") or {}).get("body") is not None or json.loads(b).get("data"): det = dv; break
        except Exception:  # noqa: BLE001
            pass
    bad = 0
    for i, (c, a) in enumerate(sorted(found.items(), key=lambda kv: kv[1]["t"])):
        for k in range(4):
            st, b = get(det % c)
            try:
                d = json.loads(b).get("data") or {}; a["body"] = d.get("body") or d.get("content") or ""; a["pub"] = d.get("publishDate") or d.get("releaseDate"); a["upd"] = d.get("updateDate") or d.get("lastUpdateTime")
                if a["body"]: break
            except Exception:  # noqa: BLE001
                pass
            time.sleep(4 + 6 * k)
        bad += not a.get("body")
        if i % 25 == 0: print("текст", i, "із", len(found), "без тексту", bad, flush=True)
        time.sleep(0.6)
    json.dump({"t": int(time.time()), "seen": seen, "items": sorted(found.values(), key=lambda a: a["t"])}, gzip.open(OUT + "/ann.json.gz", "wt"))
    print("готово: статей", len(found), "без тексту", bad, "розмір", os.path.getsize(OUT + "/ann.json.gz"))
    return 0


if __name__ == "__main__":
    sys.exit(probe() if (sys.argv[1:] or ["probe"])[0] == "probe" else run())
