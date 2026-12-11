"""Проба Nansen (безплатні кредити): розподіл власників для кількох наших монет. Ключ — лише із секрету NANSEN_KEY. Витрата: 10 кредитів на монету."""
import json, os, urllib.request, urllib.error

K = os.environ.get("NANSEN_KEY", ""); print("secret:", "set" if K else "EMPTY")
COINS = [("EDEN", "bnb", "0x235b6fe22b4642ada16d311855c49ce7de260841"), ("AT", "bnb", "0x9be61a38725b265bc3eb7bfdf17afdfc9d26c130"),
         ("SKYAI", "bnb", "0x92aa03137385f18539301349dcfc9ebc923ffb10"), ("TRUST", "base", "0x6cd905df2ed214b22e0d48ff17cd4200c1c6d8a3")]


def call(body):
    rq = urllib.request.Request("https://api.nansen.ai/api/v1/tgm/holders", data=json.dumps(body).encode(), headers={"apikey": K, "Content-Type": "application/json", "User-Agent": "crypto-data"})
    try:
        with urllib.request.urlopen(rq, timeout=60) as r:
            return r.status, r.headers.get("X-Nansen-Credits-Cost"), json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, None, e.read().decode()[:300]


for sym, chain, addr in COINS:
    for lt in ("all_holders", "exchange"):
        st, cost, d = call({"chain": chain, "token_address": addr, "label_type": lt, "aggregate_by_entity": True, "pagination": {"page": 1, "per_page": 25}})
        if st != 200:
            print(sym, lt, "http", st, d); continue
        rows = d.get("data") or []; own = [float(x.get("ownership_percentage") or 0) for x in rows]
        print("%s %s: кредитів %s, рядків %d, частка топ-5 %.1f%%, топ-10 %.1f%%, усіх %d — %.1f%%" % (sym, lt, cost, len(rows), sum(own[:5]), sum(own[:10]), len(own), sum(own)))
        for x in rows[:8]:
            print("    %-38s %6.2f%%  зміна 7д %s  30д %s" % (str(x.get("address_label") or x.get("address"))[:38], float(x.get("ownership_percentage") or 0), x.get("balance_change_7d"), x.get("balance_change_30d")))
