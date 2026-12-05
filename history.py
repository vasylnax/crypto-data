"""Щогодинний знімок сканера сквізів у data/history/YYYY-MM-DD.jsonl.
Потім по цих знімках рахуємо, як часто сетап реально давав ріст."""
import json
import os
from datetime import datetime, timezone

from collect import DATA, squeeze_scan
from squeeze_score import STABLE, rank


def main():
    d = squeeze_scan()
    if "rows" not in d:
        print("scan error", d)
        return
    now = datetime.now(timezone.utc)
    ranked = rank(d["rows"])
    snap = {
        "t": now.strftime("%Y-%m-%dT%H:%MZ"),
        "px": {r["s"]: r["price"] for r in d["rows"] if r["s"] not in STABLE},
        "hi": {r["s"]: max(k[3] for k in r["k"][-2:]) for r in d["rows"] if r["s"] not in STABLE},
        "set": [x for x in ranked if x["sc"] >= 3 or x["trig"]],
    }
    path = os.path.join(DATA, "history", now.strftime("%Y-%m-%d") + ".jsonl")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(snap, ensure_ascii=False, separators=(",", ":")) + "\n")
    with open(os.path.join(DATA, "squeeze_scan.json"), "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, separators=(",", ":"))
    print(snap["t"], len(snap["px"]), "coins,", len(snap["set"]), "setups")


if __name__ == "__main__":
    main()
