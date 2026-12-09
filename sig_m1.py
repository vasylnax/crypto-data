"""Сигнали бота v2 на хвилинних свічках: вхід лімітною заявкою +2% (чекає 6 год), далі різні стоп/тейк за ціною. Вихід /tmp/sm/res.json (гілка bt-sigm1).
Результат — без комісій і фандингу (додаються під час аналізу): [результат, хвилина виходу від входу, причина]."""
import csv, json, os
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
import numpy as np
from liq_collect import klines

OUT = "/tmp/sm"; os.makedirs(OUT, exist_ok=True)
VAR = ((0.08, 0.12), (0.04, 0.06), (0.03, 0.045), (0.02, 0.03), (0.016, 0.024), (0.01, 0.015))


def one(r, ex):
    s, t, px = r["sym"], int(r["t"]), float(r["px"]); m0 = (t + 1) * 60; d0 = date(1970, 1, 1) + timedelta(days=m0 // 1440)
    K = list(ex.map(lambda k: klines(s, d0 + timedelta(days=k)), range(5)))
    if K[0] is None:
        return None
    P = np.concatenate([k if k is not None else np.full((1440, 5), np.nan) for k in K]); i0 = m0 % 1440; e = px * 1.02; fill = None
    for i in range(i0, i0 + 360):
        if np.isfinite(P[i, 1]) and P[i, 1] >= e:
            fill = i; break
    if fill is None:
        return {"sym": s, "t": t, "fill": None}
    out = {}
    for sl, tp in VAR:
        res = None
        for i in range(fill + 1, min(fill + 1 + 72 * 60, len(P))):
            h, l, c = P[i, 1], P[i, 2], P[i, 3]
            if not np.isfinite(c):
                continue
            if h / e - 1 >= sl:
                res = [-sl, i - fill, "s"]; break
            if l / e - 1 <= -tp:
                res = [tp, i - fill, "t"]; break
            last = c; li = i
        if res is None:
            res = [float(1 - last / e), li - fill, "h"]
        out["%g/%g" % (sl * 100, tp * 100)] = res
    return {"sym": s, "t": t, "fill": fill - i0, "v": out}


if __name__ == "__main__":
    R = list(csv.DictReader(open("research/replay/v2_signals.csv"))); res = []
    with ThreadPoolExecutor(10) as ex:
        for k, r in enumerate(R):
            try:
                x = one(r, ex)
            except Exception as e:  # noqa: BLE001
                x = None; print("помилка", r["sym"], r["t"], type(e).__name__, str(e)[:80], flush=True)
            if x:
                res.append(x)
            if k % 200 == 0:
                print(k, len(res), flush=True)
    json.dump(res, open(OUT + "/res.json", "w")); print("готово", len(res), "із", len(R), "| налито", sum(1 for x in res if x["fill"] is not None))
