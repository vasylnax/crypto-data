"""Посилення v2: кошики приросту OI (G1), менші монети (G2), стійкість виходів (G3). Чесна модель, три роки."""
import sys, glob, os; sys.path.insert(0,'research')
import bth_lib as L, numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
FEE,LIM,WAIT,COOL=0.001,0.02,6,24
def sim(df,mask,stop=0.08,tp=0.12,hold=72):
    c=df.c.values;h=df.h.values;l=df.l.values;fr=df.fr.values;t=df.index.values;n=len(c);out=[];free=-1
    for i in np.flatnonzero(mask):
        if i<=free or i+hold+WAIT+2>=n: continue
        e=c[i]*(1+LIM); s0=None
        for j in range(i+1,i+WAIT+1):
            if h[j]>=e: s0=j;break
        if s0 is None: free=i+WAIT-1; continue
        if h[s0]/e-1>=stop: p,j=-stop-FEE,s0
        else:
            p=None
            for j in range(s0+1,s0+hold+1):
                if h[j]/e-1>=stop: p=-stop;break
                if l[j]/e-1<=-tp: p=tp;break
            if p is None: p=1-c[j]/e
            p=p+fr[s0+1:j+1].sum()-FEE
        out.append((int(t[i]),p)); free=j+COOL
    return out
SKIP=('BTCUSDT','ETHUSDT','USDCUSDT','BTCDOMUSDT'); main0=int(L.load('/tmp/bth_local/BTCUSDT.npz').index[0])
core=lambda F,lo=0.15,hi=9:(F.f<=-0.05)&(F.f>=-0.15)&(F.oi24>=lo)&(F.oi24<hi)&(F.r24>=0)&(F.oiusd<1.1e7)
V={'v2 база (обсяг >= $3 млн)':(lambda F:core(F)&(F.qv24>3e6),{}),
   'G1 OI за добу +15–25%':(lambda F:core(F,0.15,0.25)&(F.qv24>3e6),{}),'G1 OI за добу +25–40%':(lambda F:core(F,0.25,0.40)&(F.qv24>3e6),{}),'G1 OI за добу >= +40%':(lambda F:core(F,0.40)&(F.qv24>3e6),{}),
   'G1 OI за добу >= +60%':(lambda F:core(F,0.60)&(F.qv24>3e6),{}),
   'G2 обсяг $1–3 млн':(lambda F:core(F)&(F.qv24>1e6)&(F.qv24<=3e6),{}),'G2 обсяг $3–10 млн':(lambda F:core(F)&(F.qv24>3e6)&(F.qv24<=1e7),{}),'G2 обсяг > $10 млн':(lambda F:core(F)&(F.qv24>1e7),{}),
   'G3 стоп 6 / тейк 9':(lambda F:core(F)&(F.qv24>3e6),{'stop':.06,'tp':.09}),'G3 стоп 10 / тейк 15':(lambda F:core(F)&(F.qv24>3e6),{'stop':.10,'tp':.15}),
   'G3 стоп 8 / тейк 16':(lambda F:core(F)&(F.qv24>3e6),{'tp':.16}),'G3 стоп 8 / тейк 8':(lambda F:core(F)&(F.qv24>3e6),{'tp':.08}),
   'G3 тримати до 24 год':(lambda F:core(F)&(F.qv24>3e6),{'hold':24}),'G3 тримати до 48 год':(lambda F:core(F)&(F.qv24>3e6),{'hold':48})}
res={k:[] for k in V}
for yi,(d,name) in enumerate((('/tmp/bth_y3','2023-24'),('/tmp/bth_y2','2024-25'),('/tmp/bth_local','2025-26'))):
    for fn in sorted(glob.glob(d+'/*.npz')):
        if os.path.basename(fn)[:-4] in SKIP: continue
        try: df=L.load(fn)
        except Exception: continue
        if len(df)<24*40: continue
        F=L.feats(df); F['oiusd']=df.oi*df.c
        for k,(f,kw) in V.items():
            m=f(F).fillna(False).values
            if m.any(): res[k]+=[(yi,)+x for x in sim(df,m,**kw) if not (yi==1 and x[0]>=main0)]
    print(name,'готово',flush=True)
for nm,v in res.items():
    if len(v)<50: print('%-30s мало (%d)'%(nm,len(v))); continue
    A=pd.DataFrame(v,columns=['yi','t','p']); A['half']=0
    for yi in range(3):
        m=A.yi==yi
        if m.any(): A.loc[m,'half']=2*yi+(A.t[m]>=A.t[m].median()).astype(int)
    ys=[A.p[A.yi==i].mean()*100 if (A.yi==i).any() else np.nan for i in range(3)]; ns=[int((A.yi==i).sum()) for i in range(3)]; hp=sum(A.p[A.half==k].mean()>0 for k in range(6) if (A.half==k).any()); se=A.p.std()/np.sqrt(len(A))*100
    print('%-30s n=%4d (%d/%d/%d) | на угоду %+.2f%% ±%.2f | роки %+.2f / %+.2f / %+.2f | плюсових %2.0f%% | піврічь + %d/6 | сума %5.0f'%(nm,len(A),ns[0],ns[1],ns[2],A.p.mean()*100,se,ys[0],ys[1],ys[2],(A.p>0).mean()*100,hp,A.p.sum()*100))
