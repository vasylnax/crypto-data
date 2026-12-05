"""Оцінка сетапу «як CKB перед ракетою» по рядку з squeeze_scan().
cut — скільки останніх годин відкинути (для перевірки на історії)."""
import datetime as dt

STABLE = {"PAXGUSDT", "XAUTUSDT", "USD1USDT", "USDEUSDT", "FDUSDUSDT", "USDPUSDT", "EURUSDT",
          "BFUSDUSDT", "RLUSDUSDT", "PYUSDUSDT", "USDCUSDT", "TUSDUSDT"}


def score(r, cut=0):
    k = r["k"][:len(r["k"]) - cut] if cut else r["k"]
    g = r["g"][:len(r["g"]) - cut] if cut else r["g"]
    if len(k) < 48 or len(g) < 24:
        return None
    tnow = k[-1][0]
    iv = r.get("fund_int") or 28800
    f8 = lambda x: x * 28800 / iv * 100  # % за 8 год
    f24 = [f8(x[1]) for x in r["fh"] if tnow - 24 * 3600 < x[0] <= tnow + 3600]
    favg = sum(f24) / len(f24) if f24 else f8(r["fund_now"])
    fneg = sum(1 for x in f24 if x < 0)
    c = [x[1] for x in k]; lows = [x[2] for x in k]; qv = [x[4] for x in k]; net = [x[5] for x in k]
    px = c[-1]
    l1 = min(lows[-72:-48]) if len(lows) >= 72 else min(lows[:-48])
    l2, l3 = min(lows[-48:-24]), min(lows[-24:])
    chg72, chg24 = (px / c[0] - 1) * 100, (px / c[-25] - 1) * 100
    net24, qv24, net72 = sum(net[-24:]), sum(qv[-24:]), sum(net)
    nr = net24 / qv24 * 100 if qv24 else 0
    avgv = sum(qv[-26:-2]) / 24 if qv24 else 0
    vr = qv[-2] / avgv if avgv else 0          # остання ЗАКРИТА година
    vr2 = (qv[-2] + qv[-3]) / 2 / avgv if avgv else 0
    crowd, top = g[-1][1], g[-1][2]
    crowd24 = sum(x[1] for x in g[-24:]) / 24
    top6 = g[-7][2] if len(g) >= 7 else top
    oi = g[-1][3]; oi24 = g[-25][3] if len(g) >= 25 else g[0][3]
    sc, why = 0, []
    if favg <= -0.3: sc += 3; why.append("fund--")
    elif favg <= -0.1: sc += 2; why.append("fund-")
    elif favg <= -0.03: sc += 1; why.append("fund~")
    if f24 and fneg == len(f24) and favg < 0: sc += 1
    if crowd24 < 0.9: sc += 2; why.append("crowdS")
    elif crowd24 < 1.0: sc += 1
    if net24 > 0 and nr >= 3: sc += 2; why.append("spot+")
    elif net24 > 0: sc += 1
    if net72 > 0: sc += 1
    if l3 >= l2 * 0.99 and l2 >= l1 * 0.99: sc += 2; why.append("HL")
    elif l3 >= l2 * 0.99: sc += 1
    pen = []
    if chg72 > 35 or chg24 > 25: sc -= 4; pen.append("pumped")
    if l3 < l2 * 0.93: sc -= 2; pen.append("breakdown")
    if top < top6 - 0.25 and top6 > 1.1: sc -= 1; pen.append("tops_exit")
    trig = (vr >= 3 and net[-2] > 0) or (vr2 >= 2.5 and net[-2] + net[-3] > 0)
    return dict(s=r["s"], sc=sc, px=px, favg=round(favg, 3), fneg=f"{fneg}/{len(f24)}", crowd=round(crowd, 2),
                crowd24=round(crowd24, 2), top=round(top, 2), net24=round(net24 / 1e3), nr=round(nr, 1),
                net72=round(net72 / 1e3), qv24=round(qv24 / 1e6, 2), chg24=round(chg24, 1), chg72=round(chg72, 1),
                lows=f"{l1:.4g}/{l2:.4g}/{l3:.4g}", oi=round(oi / 1e3), oid=round((oi / oi24 - 1) * 100) if oi24 else 0,
                vr=round(vr, 1), trig=trig, why=" ".join(why), pen=" ".join(pen),
                t=dt.datetime.utcfromtimestamp(tnow + 7200).strftime("%d %H:%M"))


def rank(rows, cut=0):
    out = [x for x in (score(r, cut) for r in rows if r["s"] not in STABLE) if x]
    out.sort(key=lambda x: -x["sc"])
    return out
