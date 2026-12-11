"""Індекс страху/жадібності alternative.me (щодня з 2018) → /tmp/fng/fng.json: [[доба від епохи, значення], …]. Публічна адреса, без ключа."""
import json, os, urllib.request
os.makedirs("/tmp/fng", exist_ok=True)
with urllib.request.urlopen(urllib.request.Request("https://api.alternative.me/fng/?limit=0&format=json", headers={"User-Agent": "crypto-data research"}), timeout=60) as r:
    d = json.loads(r.read())["data"]
rows = sorted([int(x["timestamp"]) // 86400, int(x["value"])] for x in d)
json.dump(rows, open("/tmp/fng/fng.json", "w")); print(len(rows), rows[:1], rows[-1:])
