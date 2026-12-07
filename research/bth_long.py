"""Лонги «на ракету»: чи є плюс, якщо НЕ обрізати прибуток тейком. Стоп 8%, далі трейлінг від максимуму, до 72 год / 7 діб."""
import sys, glob, os; sys.path.insert(0,'research')
import bth_lib as L, numpy as np, pandas as pd
def sim(df,mask,stop=0.08,trail=0.15,hold=72,cool=24):
    idx=np.flatnonzero(mask.values); c=df.c.values; h=df.h.values; l=df.l.values; fr=df.fr.values; t=df.index.values; n=len(c); out=[]; free=-1
    for i in idx:
        if i<=free or i+hold>=n: continue
        e=c[i]; peak=e; pnl=None; j=i; lvl=e*(1-stop)
        for j in range(i+1,i+hold+1):
            if l[j]<=lvl: pnl=lvl/e-1; break
            if h[j]>peak:
                peak=h[j]; lvl=max(lvl,peak*(1-trail))
        if pnl is None: pnl=c[j]/e-1
        mx=h[i+1:j+1].max()/e-1
        out.append((t[i],pnl-fr[i+1:j+1].sum()-0.001,mx)); free=j+cool
    return out
EV={'будь-яка година':lambda F,df:F.qv24>0,
    'запал: обсяг x5, година +5%, біля дна':lambda F,df:(F.vrel>=5)&(F.r1>=0.05)&(F.from_lo90<0.4),
    'запал: обсяг x10, година +8%':lambda F,df:(F.vrel>=10)&(F.r1>=0.08),
    'сквіз: фанд<=-0.05, OI+15%, ціна тримається':lambda F,df:(F.f<=-0.05)&(F.oi24>=0.15)&(F.r24>=0),
    'пробій 20-денного максимуму з бази':lambda F,df:(df.c>df.h.shift(1).rolling(480,min_periods=240).max())&(F.from_lo90<0.4),
    'пробій 20-денного максимуму (будь-де)':lambda F,df:(df.c>df.h.shift(1).rolling(480,min_periods=240).max()),
    'вже летить: +20% за добу, OI росте':lambda F,df:(F.r24>=0.20)&(F.oi24>=0.20),
    'вже летить: +50% за добу':lambda F,df:(F.r24>=0.50),
    'OI +30% за добу, ціна ±3% (набирають)':lambda F,df:(F.oi24>=0.30)&(F.r24.abs()<0.03)}
V={'трейл 15%, 72г':{}, 'трейл 25%, 7 діб':{'trail':0.25,'hold':168}, 'стоп 5%, трейл 10%, 72г':{'stop':0.05,'trail':0.10}}
res={}
for fn in sorted(glob.glob('/tmp/bth_local/*.npz')):
    sym=os.path.basename(fn)[:-4]
    if sym in ('BTCUSDT','ETHUSDT','USDCUSDT','BTCDOMUSDT'): continue
    try: df=L.load(fn)
    except Exception: continue
    if len(df)<24*40: continue
    F=L.feats(df); liq=F.qv24>3e6
    for en,fm in EV.items():
        m=(fm(F,df)&liq).fillna(False)
        if not m.any(): continue
        for vn,kw in V.items():
            tr=sim(df,m,**kw)
            if tr: res.setdefault((en,vn),[]).extend(tr)
mid=int(np.median([x[0] for x in res[('будь-яка година','трейл 15%, 72г')]]))
for (en,vn),v in res.items():
    t=pd.DataFrame(v,columns=['t','net','mx']); o=t[t.t<mid]; w=t[t.t>=mid]; t['m']=t.t//720; mm=t.groupby('m').net.mean(); mc=t.groupby('m').size(); mm=mm[mc>=5]
    f=lambda z: f'{z.net.mean()*100:+5.2f}({len(z)})' if len(z)>=20 else '  —  '
    print(f'{en:44s} {vn:24s} угод={len(t):5d} сер={t.net.mean()*100:+5.2f}% він {(t.net>0).mean():.2f} | 1п {f(o)} 2п {f(w)} | міс+ {int((mm>0).sum())}/{len(mm)} | ракети: макс>+30% у {(t.mx>0.3).mean()*100:4.1f}% угод, >+100% у {(t.mx>1).mean()*100:4.2f}% | найкраща {t.net.max()*100:+.0f}% без топ-1% сер {t.net[t.net<t.net.quantile(.99)].mean()*100:+.2f}%')
