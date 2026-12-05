"""python3 score_squeeze.py [cut_hours] [top_n] [SYM1,SYM2]"""
import json
import sys

from squeeze_score import rank

d = json.load(open("data/squeeze_scan.json"))
cut = int(sys.argv[1]) if len(sys.argv) > 1 else 0
n = int(sys.argv[2]) if len(sys.argv) > 2 else 25
out = rank(d["rows"], cut)
for x in out[:n]:
    print(x)
want = sys.argv[3].split(",") if len(sys.argv) > 3 else []
for i, x in enumerate(out):
    if x["s"] in want:
        print(">>", i + 1, x)
