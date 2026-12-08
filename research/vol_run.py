"""Стоп/тейк під волатильність монети (W1–W3), три роки."""
import sys, glob, os; sys.path.insert(0,'research')
import bth_lib as L, numpy as np, pandas as pd
def sim(df,mask,stop_a,tp_a,hold=72,cool=24,lim=0.02,limwait=6):
    idx=np.flatnonzero(mask); c=df.c.values;h=df.h.values;l=df.l.values;fr=df.fr.values;t=df.index.values;n=len(c);out=[];free=-1
    for i in idx:
        if i<=free or i+72+limwait>=n: continue
        stop=stop_a[i]; tp=tp_a[i]
        if not (np.isfinite(stop) and np.isfinite(tp)): continue
        e=c[i]*(1+lim); s0=None
        for j in range(i+1,i+limwait+1):
            if h[j]>=e: s0=j;break
        if s0 is None: continue
        pnl=None
        for j in range(s0+1,s0+hold+1):
            if h[j]/e-1>=stop: pnl=-stop;break
            if l[j]/e-1<=-tp: pnl=tp;break
        if pnl is None: pnl=1-c[j]/e
        out.append((pnl+fr[s0+1:j+1].sum()-0.001,stop)); free=j+cool
    return out
V={'база 8 / 12':lambda s:(np.full(len(s),.08),np.full(len(s),.12)),'W1 стоп σ, тейк 1.5σ':lambda s:(np.clip(s,.04,.16),1.5*np.clip(s,.04,.16)),
   'W2 стоп 0.7σ, тейк 1.05σ':lambda s:(np.clip(.7*s,.03,.12),1.5*np.clip(.7*s,.03,.12)),'W3 стоп 8, тейк 1.5σ':lambda s:(np.where(np.isfinite(s),.08,np.nan),np.clip(1.5*s,.06,.30))}
for d,name in (('/tmp/bth_y3','2023-24'),('/tmp/bth_y2','2024-25'),('/tmp/bth_local','2025-26')):
    res={k:[] for k in V}; sg=[]
    for fn in sorted(glob.glob(d+'/*.npz')):
        sym=os.path.basename(fn)[:-4]
        if sym in ('BTCUSDT','ETHUSDT','USDCUSDT','BTCDOMUSDT'): continue
        try: df=L.load(fn)
        except Exception: continue
        if len(df)<24*40: continue
        F=L.feats(df)
        m=((((F.fmin72<-0.03)&(F.f>=0)&(F.r168>=0.30))|((F.f<=-0.05)&(F.oi24>=0.15)&(F.r24>=0))|((F.r24>=0.20)&(F.oi6<=-0.10)))&(F.f>=-0.15)&(F.qv24>3e6)).fillna(False).values
        if not m.any(): continue
        s=(np.log(df.c).diff().rolling(168,min_periods=100).std()*np.sqrt(24)).values; sg+=list(s[m])
        for k,f in V.items():
            a,b=f(s); res[k]+=sim(df,m,a,b)
    sg=np.array(sg); print(name,'| σ сигнальних монет: медіана %.0f%%, чверті %.0f%% і %.0f%%'%(np.nanmedian(sg)*100,np.nanquantile(sg,.25)*100,np.nanquantile(sg,.75)*100))
    for k,v in res.items():
        p=np.array([x[0] for x in v]);st=np.array([x[1] for x in v])
        print('   %-26s n=%4d на угоду %+.2f%% | плюсових %2.0f%% | серед. стоп %.1f%% | на одиницю ризику %+.3f'%(k,len(p),p.mean()*100,(p>0).mean()*100,st.mean()*100,p.mean()/st.mean()))
