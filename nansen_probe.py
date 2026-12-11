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


st, cost, d = call({"chain": "bnb", "token_address": COINS[0][2], "label_type": "all_holders", "aggregate_by_entity": False, "pagination": {"page": 1, "per_page": 10}})
print("http", st, "кредитів", cost)
for x in (d.get("data") or [])[:10] if isinstance(d, dict) else [d]:
    print(json.dumps(x, ensure_ascii=False)[:400])
