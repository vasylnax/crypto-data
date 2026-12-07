"""Що було ДО ракети. Ракета = ціна за наступні 72 години виросла на +100% (і на +50%) від поточної, при цьому за попередню добу монета ще не злетіла (<+20%).
Для кожної ознаки: як часто після неї буває ракета, порівняно зі звичайною годиною (у скільки разів частіше)."""
import sys, glob, os; sys.path.insert(0,'research')
import bth_lib as L, numpy as np, pandas as pd
rows=[]; named={}
for fn in sorted(glob.glob('/tmp/bth_local/*.npz')):
    sym=os.path.basename(fn)[:-4]
    if sym in ('BTCUSDT','ETHUSDT','USDCUSDT','BTCDOMUSDT'): continue
    try: df=L.load(fn)
    except Exception: continue
    if len(df)<24*40: continue
    F=L.feats(df); c=df.c
    fmax=df.h[::-1].rolling(72,min_periods=72).max()[::-1].shift(-1)
    F['up72']=fmax/c-1
    F['oi72']=df.oi/df.oi.shift(72)-1; F['dcrowd72']=df.crowd-df.crowd.shift(72); F['dtop72']=df.toppos-df.toppos.shift(72)
    F['snet72']=df.snet.rolling(72,min_periods=48).sum()/df.sqv.rolling(72,min_periods=48).sum()
    F['fnet72']=df.fnet.rolling(72,min_periods=48).sum()/df.qv.rolling(72,min_periods=48).sum()
    F['vol72']=df.qv.rolling(72).sum()/df.qv.rolling(720,min_periods=360).sum().shift(72)*10
    F['rng72']=df.h.rolling(72).max()/df.l.rolling(72).min()-1
    F['f72']=(df.flast*100).rolling(72,min_periods=8).mean()
    F['hasspot']=df.sc.notna().astype(float)
    F['sym']=sym
    G=F[(F.qv24>3e6)&F.up72.notna()&(F.r24<0.2)]
    rows.append(G.iloc[::4])
    for nm in ('LIGHT','MYX','AIA','POWER','EVAA','CKB'):
        if sym==nm+'USDT':
            g=F[F.up72.notna()]; i=g.up72.idxmax() if len(g) else None
            if i is not None:
                # година перед найбільшим ривком: шукаємо першу годину, де up72>=1 у вікні 7 діб до піку
                w=g.loc[:i]; st=w[w.up72>=min(1.0,g.up72.max()*0.8)].index
                j=st[0] if len(st) else i
                named[nm]=F.loc[j,['up72','r24','r168','from_lo90','crowd','dcrowd72','toppos','dtop72','oi24','oi72','f','f72','snet72','fnet72','vol72','rng72','hasspot']].round(3).to_dict()
                named[nm]['коли']=str(pd.Timestamp('1970-01-01')+pd.Timedelta(hours=int(j)))
X=pd.concat(rows)
print('рядків',len(X),'монет',X.sym.nunique())
for thr in (1.0,0.5):
    y=X.up72>=thr; base=y.mean()
    print(f'\n=== РАКЕТА +{int(thr*100)}% за 72 години. Звичайна година: {base*100:.2f}% (монет з ракетами: {X[y].sym.nunique()}) ===')
    C={'натовп у шортах (crowd<0.8)':X.crowd<0.8,'натовп сильно в шортах (<0.6)':X.crowd<0.6,'натовп у лонгах (>2)':X.crowd>2,
       'натовп пішов у шорт за 3 доби (-0.3)':X.dcrowd72<-0.3,'топи в лонгах (>2)':X.toppos>2,'топи додали лонгів за 3 доби (+0.3)':X.dtop72>0.3,
       'OI +30% за 3 доби':X.oi72>0.3,'OI +100% за 3 доби':X.oi72>1.0,'OI +20% за добу':X.oi24>0.2,
       'фандинг мінус (<-0.02)':X.f<-0.02,'фандинг сильно мінус (<-0.1)':X.f<-0.1,'фандинг плюс (>0.01)':X.f>0.01,
       'спот: чисті покупки 3 доби >5%':X.snet72>0.05,'спот: чисті покупки >10%':X.snet72>0.10,'спот: чисті продажі <-5%':X.snet72<-0.05,
       'немає споту на Binance':X.hasspot==0,'фьючі: чисті покупки 3 доби >3%':X.fnet72>0.03,
       'обсяг 3 діб у 3+ рази вищий за звичний':X.vol72>3,'обсяг низький (<0.5 звичного)':X.vol72<0.5,
       'тиша: діапазон 3 діб <8%':X.rng72<0.08,'вже гойдає: діапазон 3 діб >40%':X.rng72>0.4,
       'біля 90-денного дна (<15%)':X.from_lo90<0.15,'вже далеко від дна (>100%)':X.from_lo90>1.0,'за тиждень уже +30%':X.r168>0.3,'за тиждень -30%':X.r168<-0.3,
       'КОМБО: OI+30%/3д і натовп у шортах':(X.oi72>0.3)&(X.crowd<0.8),'КОМБО: OI+30%/3д, фандинг мінус, вже гойдає':(X.oi72>0.3)&(X.f<-0.02)&(X.rng72>0.4),
       'КОМБО: немає споту, OI+30%, далеко від дна':(X.hasspot==0)&(X.oi72>0.3)&(X.from_lo90>1.0),
       'КОМБО: вже гойдає і обсяг x3':(X.rng72>0.4)&(X.vol72>3)}
    out=[]
    for k,m in C.items():
        m=m.fillna(False); n=int(m.sum())
        if n<200: out.append((0,k,n,None,None)); continue
        p=y[m].mean(); cov=(y&m).sum()/max(y.sum(),1)
        out.append((p/base,k,n,p,cov))
    for lift,k,n,p,cov in sorted(out,key=lambda x:-x[0]):
        print(f'  {k:48s} випадків={n:6d} ' + (f'ракета після цього: {p*100:5.2f}% (у {lift:4.1f} раза частіше) | покриває {cov*100:4.1f}% усіх ракет' if p is not None else 'мало даних'))
print('\n=== Названі монети: стан перед ривком ===')
for k,v in named.items(): print(k,v)
print('є в даних:',[nm for nm in ('LIGHT','MYX','AIA','POWER','EVAA','EVA') if os.path.exists(f'/tmp/bth_local/{nm}USDT.npz')])
