"""Разова перевірка IOTX: баланси найбільших гаманців мережі IoTeX зараз і 1/2/4/8 діб тому (JSON-RPC babel),
плюс архів Binance (OI, співвідношення топ-трейдерів, годинні свічки) за останні доби. Результат друкується в журнал і пишеться в /tmp/chain."""
import csv, io, json, os, time, urllib.request, zipfile

OUT = "/tmp/chain"; os.makedirs(OUT, exist_ok=True); RES = {}
RPC = "https://babel-api.mainnet.iotex.io"
TOP = {"#3": "0x475fe8b07398d4fe068e3841fe7872829e7c73a6", "#4": "0xa00744882684c3e4747faefd68d283ea44099d03",
       "#5": "0x5a52e96bacdabb82fd05763e25335261b270efcb", "#6": "0x931ee4fd13186946ca9b0ba29039dbc070a903c2",
       "#7": "0xe1acaf5deb43c270244c5380363288155bfcf97f", "#8": "0x68db92a6a78a39dcaff1745da9e89e230ef49d3d",
       "#10": "0x56200f2426523790948ce0af08605e84845dd4e5", "#11": "0xc50ec403cc40260f63eda9fa231281644519728a",
       "#12": "0x9d3714d241b9ae8e8402eff52ca2321bd17b4be0", "#13": "0x7ad800771743f4e29f55235a55895273035fb546",
       "#14": "0x830fd623cae748f31443b23eaacc24c4311b858f", "gate.io": "0x0d0707963952f2fba59dd06f2b425ace40b492fe",
       "#17": "0xd3cfc4b6e546bbb282b69e0c8759dbd8537b4399", "#18": "0xdfec7c670c6c5b4a9e51b30eefd445e6ace1dc66",
       "#19": "0xe2272473926d4345acdd00a790298c3c68af2938", "#20": "0x729f356323b55952878f37aa6636419ae5d8318a",
       "staking_v2": "0x04c22afae6a03438b8fed74cb1cf441168df3f12"}


def rpc(method, params):
    req = urllib.request.Request(RPC, data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode(),
                                 headers={"Content-Type": "application/json", "User-Agent": "crypto-data research"})
    with urllib.request.urlopen(req, timeout=30) as r:
        d = json.loads(r.read().decode())
    if "error" in d:
        raise RuntimeError(str(d["error"])[:200])
    return d["result"]


def chain():
    tip = int(rpc("eth_blockNumber", []), 16); res = {"tip": tip}
    ts = int(rpc("eth_getBlockByNumber", [hex(tip), False])["timestamp"], 16)
    lags = {"0d": 0, "1d": 34560, "2d": 69120, "4d": 138240, "8d": 276480}
    blk = {}
    for k, lag in lags.items():
        try:
            b = rpc("eth_getBlockByNumber", [hex(tip - lag), False]); blk[k] = [tip - lag, int(b["timestamp"], 16) - ts]
        except Exception as e:  # noqa: BLE001
            blk[k] = "ERR " + str(e)[:120]
    res["blocks"] = blk; print("blocks", blk, flush=True)
    for name, a in TOP.items():
        row = {}
        for k, lag in lags.items():
            try:
                row[k] = round(int(rpc("eth_getBalance", [a, hex(tip - lag)]), 16) / 1e18)
            except Exception as e:  # noqa: BLE001
                row[k] = "ERR " + str(e)[:100]
            time.sleep(0.15)
        res[name] = row; print(name, a, row, flush=True)
    RES["chain"] = res


def binance():
    out = {}
    for d in ("2026-12-05", "2026-12-06", "2026-12-07", "2026-12-08", "2026-12-09"):
        try:
            u = "https://data.binance.vision/data/futures/um/daily/metrics/IOTXUSDT/IOTXUSDT-metrics-%s.zip" % d
            z = zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(u, timeout=60).read()))
            rows = list(csv.DictReader(io.TextIOWrapper(z.open(z.namelist()[0]))))
            hourly = [r for r in rows if r["create_time"][14:16] == "00"]
            out[d] = [[r["create_time"][11:13], round(float(r["sum_open_interest_value"]) / 1e6, 2), r["count_toptrader_long_short_ratio"][:5],
                       r["sum_toptrader_long_short_ratio"][:5], r["count_long_short_ratio"][:5], r["sum_taker_long_short_vol_ratio"][:5]] for r in hourly]
            print("metrics", d, out[d], flush=True)
        except Exception as e:  # noqa: BLE001
            out[d] = "ERR " + str(e)[:120]; print("metrics", d, out[d], flush=True)
    try:
        u = "https://data.binance.vision/data/futures/um/daily/klines/IOTXUSDT/1h/IOTXUSDT-1h-2026-12-09.zip"
        z = zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(u, timeout=60).read()))
        k = [r for r in csv.reader(io.TextIOWrapper(z.open(z.namelist()[0]))) if r and r[0].isdigit()]
        out["k1h_0912"] = [[time.strftime("%H", time.gmtime(int(r[0]) / 1000)), r[1], r[2], r[3], r[4], round(float(r[7]) / 1e6, 1)] for r in k]
        print("klines 09.12", out["k1h_0912"], flush=True)
    except Exception as e:  # noqa: BLE001
        print("klines ERR", e, flush=True)
    RES["binance"] = out


if __name__ == "__main__":
    for f in (chain, binance):
        try:
            f()
        except Exception as e:  # noqa: BLE001
            RES[f.__name__] = "ERR " + str(e)[:200]; print(f.__name__, "ERR", e, flush=True)
    json.dump(RES, open(OUT + "/iotx.json", "w"))
