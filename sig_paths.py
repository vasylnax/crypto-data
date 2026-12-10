"""Хвилинні шляхи ціни після сигналів v2 (для перевірки трейлінгу, беззбитку, часткової фіксації, входу вище).
Для кожного сигналу: хвилини від (година сигналу + 1) на NMIN хвилин, відносно ціни сигналу px: high, low, close у float16.
Вихід /tmp/sp/paths_XX.npz (по 250 сигналів) і _log.json — гілка bt-paths."""
import csv, json, os, time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
import numpy as np
from liq_collect import klines

OUT = os.environ.get("SP_OUT", "/tmp/sp"); os.makedirs(OUT, exist_ok=True)
NMIN = int(os.environ.get("SP_NMIN", 360 + 7 * 1440))            # 6 год на налив + 7 діб утримання (для v2); L1: 30 діб + 1 год
DAYS = int(os.environ.get("SP_DAYS", 9))
SIGNALS = os.environ.get("SP_SIGNALS", "research/replay/v2_signals.csv"); CHUNK = int(os.environ.get("SP_CHUNK", 250))


def main():
    R = sorted(enumerate(csv.DictReader(open(SIGNALS))), key=lambda x: (x[1]["sym"], int(x[1]["t"])))
    cache, cur = {}, None; rows = []; nan_share = []; t0 = time.time(); part = 0
    with ThreadPoolExecutor(9) as ex:
        for k, (n, r) in enumerate(R):
            s, t, px = r["sym"], int(r["t"]), float(r["px"]); m0 = (t + 1) * 60; d0 = date(1970, 1, 1) + timedelta(days=m0 // 1440); i0 = m0 % 1440
            if s != cur:
                cache, cur = {}, s
            need = [d0 + timedelta(days=j) for j in range(DAYS)]; todo = [d for d in need if d not in cache]
            for d, a in zip(todo, ex.map(lambda d: klines(s, d), todo)):
                cache[d] = None if a is None else a[:, 1:4].astype(np.float32)
            if cache[need[0]] is None:
                continue
            P = np.concatenate([cache[d] if cache[d] is not None else np.full((1440, 3), np.nan, np.float32) for d in need])[i0:i0 + NMIN] / px
            rows.append((n, s, t, px, P.astype(np.float16))); nan_share.append(float(np.isnan(P[:, 2]).mean()))
            if len(rows) == CHUNK or (k == len(R) - 1 and rows):
                np.savez_compressed("%s/paths_%02d.npz" % (OUT, part), idx=np.array([x[0] for x in rows]), sym=np.array([x[1] for x in rows]), t=np.array([x[2] for x in rows]),
                                    px=np.array([x[3] for x in rows]), P=np.stack([x[4] for x in rows]))
                part += 1; rows = []
            if k % 100 == 0:
                print(k, part, round(time.time() - t0), flush=True)
    json.dump({"finished": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "signals": len(R), "kept": len(nan_share), "parts": part,
               "nan_mean": float(np.mean(nan_share)) if nan_share else None}, open(OUT + "/_log.json", "w"))
    print("готово", len(nan_share), "із", len(R), round(time.time() - t0))


if __name__ == "__main__":
    main()
