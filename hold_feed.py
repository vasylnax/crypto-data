"""Стрічка складу власників для паперових правил бота HL і HS (HOLD2-S, 18.12.2026): з останнього ПОВНОГО знімка CoinGecko (гілка bt-cgsnap, поле hold)
рахує для кожної монети частку найбільшої адреси (без спалених, пулів і мостів), частку 10 найбільших адрес без мітки, частку бірж і довжину списку;
якщо є повний знімок 27–34 доби тому — зміну частки 10 найбільших без мітки за цей час (для HS). Означення — як у research/hold_build.py.
python3 hold_feed.py <тека зі знімками> <тека виходу>  →  holdf.json {"t", "src", "g": {монета: [top1, w10, cex, n]}, "dw": {монета: зміна}, "dw_src"}"""
import calendar, glob, gzip, json, os, sys, time

CAT = (('ex', ('hot wallet', 'cold wallet', 'custody', 'exchange', 'deposit')), ('br', ('bridge', 'gateway', 'peg')), ('pool', ('lp', 'pool', 'poolmanager')),
       ('lock', ('vesting', 'timelock', 'treasury', 'foundation', 'ecosystem', 'staking', 'vault', 'multisig', 'safe', 'non-circulating')))


def cat(addr, label):
    a = (addr or '').lower()
    if a.startswith('0x0000000000') or a.startswith('0xdead000000'):
        return 'burn'
    lab = (label or '').lower()
    if lab:
        for k, ws in CAT:
            if any(w in lab for w in ws):
                return k
    return ''


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def feat(h):
    """h = [[адреса12, мітка, % емісії, кількість], …] за спаданням → [top1, w10, cex, n] у частках."""
    s = [min(max(num(x[2]) / 100, 0.0), 1.5) for x in h]; c = [cat(x[0], x[1]) for x in h]
    free = [s[i] for i in range(len(h)) if c[i] not in ('burn', 'pool', 'br')]; un = [s[i] for i in range(len(h)) if c[i] == '']
    return [round(sum(free[:1]), 5), round(sum(un[:10]), 5), round(sum(s[i] for i in range(len(h)) if c[i] == 'ex'), 5), len(h)]


def stamp(fn):
    return calendar.timegm(time.strptime(os.path.basename(fn)[:11], '%Y%m%d_%H'))


def full(fn):
    try:
        d = json.load(gzip.open(fn, 'rt'))
    except Exception:  # noqa: BLE001
        return None
    h = d.get('hold') or {}
    return h if len(h) >= 50 else None


if __name__ == '__main__':
    src, out = sys.argv[1], sys.argv[2]; os.makedirs(out, exist_ok=True)
    fs = sorted(glob.glob(src + '/*.json.gz'), key=stamp); cur = None
    for fn in reversed(fs[-12:]):                           # останній повний знімок серед дванадцяти найсвіжіших
        h = full(fn)
        if h:
            cur = (fn, h); break
    if not cur:
        print('повного знімка серед останніх немає — стрічку не оновлюю'); sys.exit(0)
    t0 = stamp(cur[0]); g = {s: feat(h) for s, h in cur[1].items() if h}
    old = sorted((abs(t0 - stamp(fn) - 30 * 86400), fn) for fn in fs if 27 * 86400 <= t0 - stamp(fn) <= 34 * 86400); dw = {}; dsrc = None
    for _, fn in old[:40]:
        h = full(fn)
        if h:
            dsrc = os.path.basename(fn)
            for s, hh in h.items():
                if hh and s in g and len(hh) >= 20 and g[s][3] >= 20:
                    dw[s] = round(g[s][1] - feat(hh)[1], 5)
            break
    json.dump({'t': t0, 'src': os.path.basename(cur[0]), 'g': g, 'dw': dw, 'dw_src': dsrc}, open(out + '/holdf.json', 'w'), separators=(',', ':'))
    lo = sum(1 for v in g.values() if 0 < v[0] <= .2017)
    print('знімок %s: монет %d, з найбільшою адресою <= 20.17%%: %d; зміна за місяць: %s (%d монет, з приростом >= 1.17 пп: %d)' % (os.path.basename(cur[0]), len(g), lo, dsrc or 'ще немає знімка 27–34 доби тому', len(dw), sum(1 for v in dw.values() if v >= .011686)))
