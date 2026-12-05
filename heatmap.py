#!/usr/bin/env python3
"""Оцінка карти ліквідацій + стакан для монети з data/watch/<SYM>.json.

Метод (як у Coinglass, але спрощено): коли OI росте на інтервалі з ціною p,
нові позиції ділимо на лонги/шорти за часткою taker-обсягу і розкладаємо
по плечах 10/25/50/100x. Ліквідація лонга ~ p*(1-1/L), шорта ~ p*(1+1/L).
Рівні, через які ціна вже пройшла, вважаються спрацьованими і видаляються.
Коли OI падає, усі живі рівні зменшуються пропорційно.
Дані OI — з Gate (абсолютні суми лише по Gate, важливий розподіл).

Використання: python3 heatmap.py ZEC [out.png]
"""
import json
import os
import sys
from datetime import datetime, timezone, timedelta

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

LEV = {10: 0.30, 25: 0.30, 50: 0.25, 100: 0.15}
MMR = 0.005


def load(sym):
    sym = sym.upper()
    if not sym.endswith("USDT"):
        sym += "USDT"
    root = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(root, "data", "watch", sym + ".json"), encoding="utf-8") as f:
        return sym, json.load(f)


def series(g):
    """1h за 7 днів + 15m за останні 2 дні, без дублів."""
    h = sorted(g.get("stats_1h", []), key=lambda x: x["time"])
    m = sorted(g.get("stats_15m", []), key=lambda x: x["time"])
    if m:
        h = [x for x in h if x["time"] < m[0]["time"]]
    return h + m


def build(rows, nbins=160):
    prices = [float(x["mark_price"]) for x in rows if float(x["mark_price"]) > 0]
    cur = prices[-1]
    lo, hi = cur * 0.55, cur * 1.6
    edges = np.linspace(lo, hi, nbins + 1)
    mid = (edges[:-1] + edges[1:]) / 2
    longs = np.zeros(nbins)
    shorts = np.zeros(nbins)
    prev_oi = None
    for x in rows:
        p = float(x["mark_price"])
        oi = float(x.get("open_interest_usd") or 0)
        if p <= 0 or oi <= 0:
            continue
        # спрацювали рівні, через які пройшла ціна
        longs[mid >= p] = 0
        shorts[mid <= p] = 0
        if prev_oi:
            d = oi - prev_oi
            if d > 0:
                lt = float(x.get("long_taker_size") or 0)
                st = float(x.get("short_taker_size") or 0)
                lf = lt / (lt + st) if lt + st > 0 else 0.5
                for L, w in LEV.items():
                    lp = p * (1 - 1 / L + MMR)
                    sp = p * (1 + 1 / L - MMR)
                    i = np.searchsorted(edges, lp) - 1
                    j = np.searchsorted(edges, sp) - 1
                    if 0 <= i < nbins:
                        longs[i] += d * lf * w
                    if 0 <= j < nbins:
                        shorts[j] += d * (1 - lf) * w
            elif d < 0 and prev_oi > 0:
                k = oi / prev_oi
                longs *= k
                shorts *= k
        prev_oi = oi
    return cur, mid, longs, shorts


def walls(d, cur):
    out = []
    for name, book in (("spot", d.get("spot_book")), ):
        if not book:
            continue
        for side in ("bids", "asks"):
            for p, q in book[side]:
                p, q = float(p), float(q)
                out.append((name, side, p, p * q))
    g = d.get("gate", {}).get("book")
    if g:
        for side in ("bids", "asks"):
            for o in g.get(side, []):
                p = float(o["p"])
                out.append(("gate", side, p, None if "s" not in o else float(o["s"])))
    return out


def clusters(mid, arr, n=4):
    idx = np.argsort(arr)[::-1][:n]
    return [(float(mid[i]), float(arr[i])) for i in sorted(idx, key=lambda i: arr[i], reverse=True) if arr[i] > 0]


def main():
    sym, d = load(sys.argv[1] if len(sys.argv) > 1 else "ZEC")
    out = sys.argv[2] if len(sys.argv) > 2 else f"/tmp/{sym}_heatmap.png"
    rows = series(d["gate"])
    cur, mid, longs, shorts = build(rows)

    # спотові стіни (сума $ у кошиках по 0.5% від ціни)
    book = d.get("spot_book")
    bw = np.zeros_like(mid)
    aw = np.zeros_like(mid)
    if book:
        edges_step = mid[1] - mid[0]
        for side, arr in (("bids", bw), ("asks", aw)):
            for p, q in book[side]:
                p, q = float(p), float(q)
                i = int(round((p - mid[0]) / edges_step))
                if 0 <= i < len(mid):
                    arr[i] += p * q

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 8), sharey=True,
                                   gridspec_kw={"width_ratios": [3, 1.4]})
    times = [datetime.fromtimestamp(x["time"], timezone.utc) + timedelta(hours=2) for x in rows]
    px = [float(x["mark_price"]) for x in rows]
    ax1.plot(times, px, color="#222", lw=1.2)
    ax1.axhline(cur, color="#888", ls="--", lw=0.8)
    ax1.set_title(f"{sym}: ціна (Gate, 7 днів), зараз {cur:g}")
    ax1.grid(alpha=0.25)
    h = mid[1] - mid[0]
    ax2.barh(mid, longs / 1e3, height=h, color="#2a9d5c", label="ліквідації лонгів (нижче)")
    ax2.barh(mid, -shorts / 1e3, height=h, color="#d1495b", label="ліквідації шортів (вище)")
    if book:
        ax2.barh(mid, bw / 1e3, height=h, color="#2a9d5c", alpha=0.25, label="спот-стіни купівлі")
        ax2.barh(mid, -aw / 1e3, height=h, color="#d1495b", alpha=0.25, label="спот-стіни продажу")
    ax2.axhline(cur, color="#888", ls="--", lw=0.8)
    ax2.set_title("оцінка ліквідацій, $k")
    ax2.legend(fontsize=7, loc="lower right")
    ax2.grid(alpha=0.25)
    lo = min(min(px), cur * 0.7)
    hi = max(max(px), cur * 1.35)
    ax1.set_ylim(lo, hi)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(out, dpi=110)

    above = shorts.copy(); above[mid <= cur] = 0
    below = longs.copy(); below[mid >= cur] = 0
    res = {
        "symbol": sym, "price": cur,
        "short_liq_above_total_k": round(above.sum() / 1e3),
        "long_liq_below_total_k": round(below.sum() / 1e3),
        "top_short_clusters": [(round(p, 6), round(v / 1e3)) for p, v in clusters(mid, above)],
        "top_long_clusters": [(round(p, 6), round(v / 1e3)) for p, v in clusters(mid, below)],
    }
    if book:
        bwall = sorted(((float(p) * float(q), float(p)) for p, q in book["bids"]), reverse=True)[:4]
        awall = sorted(((float(p) * float(q), float(p)) for p, q in book["asks"]), reverse=True)[:4]
        res["spot_bid_walls"] = [(p, round(v / 1e3)) for v, p in bwall]
        res["spot_ask_walls"] = [(p, round(v / 1e3)) for v, p in awall]
    print(json.dumps(res, ensure_ascii=False))
    print("png:", out)


if __name__ == "__main__":
    main()
