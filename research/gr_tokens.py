"""HOLD (HYPOTHESES.md 12.12.2026): список токенів і дат для збору історичних власників (GoldRush). Мережа й адреса — CoinGecko (/tmp/cgx/x_coins.json.gz), початок — перша година наших даних.
ST_SUP=cg3 python3 research/gr_tokens.py → research/replay/gr_tokens.json"""
import os, sys, gzip, json, pickle, warnings; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); warnings.filterwarnings('ignore')
from datetime import datetime, timedelta, timezone
import st_lib as S

CH = {'ethereum': 'eth-mainnet', 'binance-smart-chain': 'bsc-mainnet', 'base': 'base-mainnet', 'polygon-pos': 'matic-mainnet', 'optimistic-ethereum': 'optimism-mainnet', 'xdai': 'gnosis-mainnet'}
day = lambda h: datetime.fromtimestamp(h * 3600, timezone.utc).date()

if __name__ == '__main__':
    XC = json.load(gzip.open('/tmp/cgx/x_coins.json.gz')); names = S.all_names(); out = []; REC = pickle.load(open('/tmp/ws3/lstop6_rec.pkl', 'rb')); sig = {}
    for r in REC:
        sig.setdefault(names[r['ci']], set()).update((day(r['t']) - timedelta(days=k)).isoformat() for k in (1, 8, 31))   # останній повний день перед сигналом, тиждень і місяць до нього
    for s in names:
        v = XC.get(s) or {}; nat = v.get('native'); pl = {a: b for a, b in (v.get('platforms') or {}).items() if a and b}
        if nat not in CH or nat not in pl or any('tokenized stock' in c.lower() for c in v.get('categories') or []):
            continue
        df = S.load_st(s); d0 = day(int(df.index[0])); out.append(dict(s=s, chain=CH[nat], addr=pl[nat].lower(), d0=d0.isoformat(), multi=len(pl) > 1, extra=sorted(sig.get(s, ()))))
    json.dump(out, open('research/replay/gr_tokens.json', 'w')); end = datetime(2026, 12, 1).date(); calls = 0
    for t in out:
        a = max(datetime(2023, 11, 1).date(), datetime.fromisoformat(t['d0']).date() - timedelta(days=31)); m = (end.year - a.year) * 12 + end.month - a.month + (1 if a.day == 1 else 0); calls += max(m, 0) + len(t['extra'])
    cov = sum(names[r['ci']] in {t['s'] for t in out} for r in REC)
    import collections; print('сигналів L1 покрито %d із %d' % (cov, len(REC))); print('токенів %d: %s | на кількох мережах %d | із сигналами L1 %d | запитів близько %d → до %d кредитів' % (len(out), dict(collections.Counter(t['chain'] for t in out)), sum(t['multi'] for t in out), sum(bool(t['extra']) for t in out), calls, calls * 2))
