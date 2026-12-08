"""Варіанти виходу з шортів (гіпотези V1–V9)."""
import sys, glob, os; sys.path.insert(0,'research')
import bth_lib as L, numpy as np, pandas as pd
def sim(df,mask,v,stop=0.08,tp=0.12,hold=72,cool=24,lim=0.02,limwait=6):
    idx=np.flatnonzero(mask); c=df.c.values;h=df.h.values;l=df.l.values;fr=df.fr.values;fl=df.flast.values;t=df.index.values;n=len(c);out=[];free=-1
    tp=v.get('tp',tp); hold=v.get('hold',hold)
    for i in idx:
        if i<=free or i+72+limwait>=n: continue
        e=c[i]*(1+lim); s0=None
        for j in range(i+1,i+limwait+1):
            if h[j]>=e: s0=j;break
        if s0 is None: continue
        pnl=None; best=e
        for j in range(s0+1,s0+hold+1):
            if h[j]/e-1>=stop: pnl=-stop;break
            if tp and l[j]/e-1<=-tp: pnl=tp;break
            if 'trail' in v and best<=e*(1-v['trail'][0]) and h[j]>=best*(1+v['trail'][1]): pnl=1-best*(1+v['trail'][1])/e;break
            best=min(best,l[j]); cur=1-c[j]/e
            if 'flat' in v and j-s0==24 and v['flat'][0]<=cur<=v['flat'][1]: pnl=cur;break
            if 'fund' in v and fl[j]*100<=v['fund']: pnl=cur;break
        if pnl is None: pnl=1-c[j]/e
        out.append((t[i],pnl+fr[s0+1:j+1].sum()-0.001,j-s0)); free=j+cool
    return out
DATA={}
for fn in sorted(glob.glob(os.environ.get('BTH','/tmp/bth_local')+'/*.npz')):
    sym=os.path.basename(fn)[:-4]
    if sym in ('BTCUSDT','ETHUSDT','USDCUSDT','BTCDOMUSDT'): continue
    try: df=L.load(fn)
    except Exception: continue
    if len(df)<24*40: continue
    F=L.feats(df)
    m=((((F.fmin72<-0.03)&(F.f>=0)&(F.r168>=0.30))|((F.f<=-0.05)&(F.oi24>=0.15)&(F.r24>=0))|((F.r24>=0.20)&(F.oi6<=-0.10)))&(F.f>=-0.15)&(F.qv24>3e6)).fillna(False).values
    if m.any(): DATA[sym]=(df,m)
mid=int(np.median(np.concatenate([df.index.values[::50] for df,_ in DATA.values()])))
V=[('база: стоп 8, тейк 12, 72 год',{}),('V1 через 24 год у межах ±2% → вихід',{'flat':(-.02,.02)}),('V2 через 24 год у мінусі → вихід',{'flat':(-1,0)}),('V3 фандинг <= -0.1% → вихід',{'fund':-0.1}),
   ('V4 трейлінг: після +6% відкат 4%',{'trail':(.06,.04)}),('V5 тримати 24 год',{'hold':24}),('V6 тримати 48 год',{'hold':48}),('V7 тейк 8%',{'tp':.08}),('V8 тейк 20%',{'tp':.20}),('V9 без тейку',{'tp':0}),
   ('(довідково) через 24 год у плюсі >2% → вихід',{'flat':(.02,1)})]
base=None
for name,v in V:
    tr=[]
    for sym,(df,m) in DATA.items(): tr+=sim(df,m,v)
    t=np.array([x[0] for x in tr]);p=np.array([x[1] for x in tr]);d=np.array([x[2] for x in tr]);a=p[t<mid];b=p[t>=mid]
    r=(p.mean()*100,a.mean()*100,b.mean()*100)
    if base is None: base=r
    print('%-46s n=%d серед. %+.2f%% | 1п %+.2f%% (%+.2f) | 2п %+.2f%% (%+.2f) | плюсових %.0f%% | тримає %.0f год | на добу утримання %+.2f%%'%(name,len(p),r[0],r[1],r[1]-base[1],r[2],r[2]-base[2],(p>0).mean()*100,d.mean(),p.sum()/d.sum()*24*100))
