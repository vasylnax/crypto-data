"""Проба Nansen (безплатні кредити): розподіл власників для кількох наших монет. Ключ — лише із секрету NANSEN_KEY. Витрата: 10 кредитів на монету."""
import json, os, urllib.request, urllib.error

K = os.environ.get("NANSEN_KEY", ""); print("secret:", "set" if K else "EMPTY")
COINS = [("EDEN", "bnb", "0x235b6fe22b4642ada16d311855c49ce7de260841"), ("AT", "bnb", "0x9be61a38725b265bc3eb7bfdf17afdfc9d26c130"),
         ("SKYAI", "bnb", "0x92aa03137385f18539301349dcfc9ebc923ffb10"), ("TRUST", "base", "0x6cd905df2ed214b22e0d48ff17cd4200c1c6d8a3")]


def call(path, body):
    rq = urllib.request.Request("https://api.nansen.ai/api/v1/" + path, data=json.dumps(body).encode(), headers={"apikey": K, "Content-Type": "application/json", "User-Agent": "crypto-data"})
    try:
        with urllib.request.urlopen(rq, timeout=90) as r:
            return r.status, {k: v for k, v in r.headers.items() if "credit" in k.lower()}, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, {}, e.read().decode()[:400]


# Проба історичних знімків (бета): хто тримав EDEN у мережі BNB на минулу дату. До 2 запитів.
for d in ("2026-10-15", "2026-12-01"):
    st, cr, x = call("tgm/historical-top-holders", {"chain": "bnb", "token_address": COINS[0][2], "as_of_date": d})
    print("historical-top-holders", d, "http", st, cr)
    rows = (x.get("data") if isinstance(x, dict) else None) or []
    print("  рядків", len(rows), "| ключі:", list(rows[0])[:20] if rows else str(x)[:400])
    for r in rows[:8]:
        print("   ", json.dumps(r, ensure_ascii=False)[:330])
    if st != 200:
        break
