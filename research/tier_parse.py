"""TIER: розбір оголошень Binance «Leverage & Margin Tiers» (дерево вузлів) → події (монета, час публікації, час чинності, напрям).
Запуск (дані зовнішні — ізольовано): python3 -I tier_parse.py <ann.json.gz> <events.json>"""
import gzip, json, re, sys, time, calendar, collections, html

SYM = re.compile(r"(?<![A-Z0-9])([A-Z0-9]{2,20}USD[TC])(?![A-Z0-9])")
DT = re.compile(r"(\d{4}-\d\d-\d\d)\s+(\d\d:\d\d)\s*\(UTC\)")
BLOCK = {"p", "li", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote"}


def text(n):
    if not isinstance(n, dict): return ""
    if n.get("node") == "text": return n.get("text") or ""
    return "".join(text(c) for c in n.get("child") or [])


def has(n, tag):
    return isinstance(n, dict) and (n.get("tag") == tag or any(has(c, tag) for c in n.get("child") or []))


def rows(n, out):
    if not isinstance(n, dict): return
    if n.get("tag") == "tr":
        r = []
        for c in n.get("child") or []:
            if isinstance(c, dict) and c.get("tag") in ("td", "th"):
                at = c.get("attr") or {}; cs = at.get("colspan") or at.get("colSpan") or 1
                try: cs = max(1, min(12, int(cs[0] if isinstance(cs, list) else cs)))
                except Exception: cs = 1
                r += [html.unescape(re.sub(r"\s+", " ", text(c))).replace("\xa0", " ").strip()] * cs
        out.append(r); return
    for c in n.get("child") or []: rows(c, out)


def walk(n, out):
    if not isinstance(n, dict): return
    tg = n.get("tag")
    if tg == "table":
        r = []; rows(n, r); out.append(("table", r)); return
    if n.get("node") == "text":
        t = (n.get("text") or "").strip()
        if t: out.append(("text", t))
        return
    if tg in BLOCK and not has(n, "table"):
        t = html.unescape(re.sub(r"\s+", " ", text(n))).replace("\xa0", " ").strip()
        if t: out.append(("text", t))
        return
    for c in n.get("child") or []: walk(c, out)


def num(s):
    v = [float(x.replace(",", "")) for x in re.findall(r"\d[\d,]*(?:\.\d+)?", s)]
    return max(v) if v else None


def lev(s):
    s = s.replace("×", "x")
    v = [float(x) for x in re.findall(r"(\d+(?:\.\d+)?)\s*(?=x|X|\s*-|\s*–|$)", s)]
    v = [x for x in v if 1 <= x <= 200]
    return max(v) if v else None


def tiers(tabs):
    """Із таблиць групи → (плече до, після; найбільший ліміт до, після; ліміт на найбільшому плечі до, після)."""
    B, A = [], []
    for r in tabs:
        n = len(r)
        if n < 4 or n % 2: continue
        h = n // 2; b, a = r[:h], r[h:]
        lb, la = lev(b[0]), lev(a[0]); pb, pa = num(b[1]), num(a[1])
        if lb and pb and "x" in b[0].lower(): B.append((lb, pb))
        if la and pa and "x" in a[0].lower(): A.append((la, pa))
    if not B or not A: return None
    mb, ma = max(x[0] for x in B), max(x[0] for x in A)
    return mb, ma, max(x[1] for x in B), max(x[1] for x in A), max(p for l, p in B if l == mb), max(p for l, p in A if l == ma)


def direction(q):
    if q is None: return "unk"
    mb, ma, cb, ca, fb, fa = q
    dn = (ma < mb) + (ca < cb); up = (ma > mb) + (ca > cb)   # як записано наперед: найбільше плече і найбільший ліміт позиції
    return "tight" if dn and not up else "loose" if up and not dn else "mixed" if up and dn else "same"


def main(src, dst):
    A = json.load(gzip.open(src))["items"]; E = []; stat = collections.Counter(); bad = []
    for a in A:
        try: tree = json.loads(a.get("body") or "{}")
        except Exception: stat["тіло не JSON"] += 1; continue
        out = []; walk(tree, out); full = " ".join(t for k, t in out if k == "text")
        upd = bool(re.search(r"updated on|amended on|was updated|last amended", full, re.I)); m0 = DT.search(full)
        t0 = calendar.timegm(time.strptime(m0.group(1) + " " + m0.group(2), "%Y-%m-%d %H:%M")) if m0 else None
        groups = []; cur = None
        for k, v in out:
            if k == "text":
                s = list(dict.fromkeys(SYM.findall(v)))
                if s and len(v) < 1500:
                    m = DT.search(v); cur = {"syms": s, "teff": calendar.timegm(time.strptime(m.group(1) + " " + m.group(2), "%Y-%m-%d %H:%M")) if m else t0, "tabs": [], "hdr": v[:160]}; groups.append(cur)
            elif cur is not None:
                cur["tabs"] += v
        n_ev = 0
        for g in groups:
            if not g["tabs"]: continue
            q = tiers(g["tabs"]); d = direction(q); stat[d] += len(g["syms"]); n_ev += len(g["syms"])
            for s in g["syms"]:
                E.append({"s": s, "t": a["t"] // 1000, "teff": g["teff"], "dir": d, "art": a["code"], "upd": upd, "q": q, "title": a["title"][:90]})
        if not n_ev: bad.append((time.strftime("%Y-%m-%d", time.gmtime(a["t"] / 1000)), a["title"][:80], sum(k == "table" for k, _ in out)))
    json.dump(E, open(dst, "w"))
    print("статей", len(A), "подій", len(E), "напрями", dict(stat)); print("статей без жодної події:", len(bad))
    for b in bad[:12]: print("   ", b)
    yr = collections.Counter((time.strftime("%Y", time.gmtime(e["t"])), e["dir"]) for e in E)
    for y in sorted({k[0] for k in yr}): print(y, {d: yr[(y, d)] for d in ("tight", "loose", "mixed", "same", "unk")})
    lag = sorted((e["teff"] - e["t"]) / 3600 for e in E if e["teff"]); print("від публікації до чинності, год: медіана %.0f, 10%% %.0f, 90%% %.0f; без часу чинності %d" % (lag[len(lag) // 2], lag[len(lag) // 10], lag[9 * len(lag) // 10], sum(not e["teff"] for e in E)))
    print("унікальних монет", len({e["s"] for e in E}), "статей з приміткою про оновлення", len({e["art"] for e in E if e["upd"]}), "із", len({e["art"] for e in E}))
    import random; random.seed(1)
    for d in ("tight", "loose", "mixed", "same"):
        for e in random.sample([e for e in E if e["dir"] == d], 3): print("   ", d, time.strftime("%Y-%m-%d", time.gmtime(e["t"])), e["s"], e["q"])
    ln = collections.Counter(len(r) for a in A for k, v in (lambda o: (walk(json.loads(a["body"]), o), o)[1])([]) if k == "table" for r in v); print("довжини рядків таблиць:", dict(sorted(ln.items())))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
