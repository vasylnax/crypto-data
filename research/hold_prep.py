"""Відновлення вхідних файлів для hold_build.py / hold2_build.py (раніше робились у сесії без скрипта; 29.12.2026).
Потрібно: /tmp/hold/bq.csv (результат research/bq_holders.sql), /tmp/cgx/x_coins.json.gz (гілка bt-cg3x), знімки /tmp/cgs/snap/*.json.gz (гілка bt-cgsnap).
python3 -I research/hold_prep.py → /tmp/hold/ti_sym.json (номер токена в запиті → монета), /tmp/hold/labels_raw.pkl (перші 12 знаків адреси → мітка CoinGecko)."""
import gzip, json, os, pickle, re

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    sql = open(os.path.join(HERE, 'bq_holders.sql'), encoding='utf-8').read()
    seg = sql[sql.index('UNNEST(['):]; seg = seg[:seg.index(']')]
    toks = re.findall(r"'(0x[0-9a-fA-F]{40})'", seg)
    co = json.load(gzip.open('/tmp/cgx/x_coins.json.gz'))
    by = {}
    for sym, v in co.items():
        a = ((v.get('platforms') or {}).get('ethereum') or '').lower()
        if a:
            by.setdefault(a, []).append(sym)
    syms, miss, multi = [], 0, 0
    for a in toks:
        c = sorted(by.get(a.lower(), []))
        if not c:
            miss += 1; syms.append('?' + a[:10])
        else:
            multi += len(c) > 1; syms.append(c[0])
    json.dump(syms, open('/tmp/hold/ti_sym.json', 'w'))
    LAB = {}
    D = '/tmp/cgs/snap'
    for f in sorted(os.listdir(D)):
        z = json.load(gzip.open(os.path.join(D, f)))
        for h in (z.get('hold') or {}).values():
            for x in h:
                if x[0] and x[1]:
                    LAB[x[0].lower()] = x[1]
    pickle.dump(LAB, open('/tmp/hold/labels_raw.pkl', 'wb'))
    print('токенів у запиті %d, без монети %d, з кількома монетами %d | адрес із міткою %d' % (len(toks), miss, multi, len(LAB)))


if __name__ == '__main__':
    main()
