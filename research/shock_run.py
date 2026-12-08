"""«Поштовх» ринку: дострокове закриття шортів (P1–P6). Чесна модель входу, три роки."""
import sys, glob, os; sys.path.insert(0,'research')
import bth_lib as L, numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
STOP,TP,HOLD,COOL,FEE,LIM,WAIT=0.08,0.12,72,24,0.001,0.02,6
def sim(df,mask,shock,losers):
    c=df.c.values;h=df.h.values;l=df.l.values;fr=df.fr.values;t=df.index.values;n=len(c);out=[];free=-1
    for i in np.flatnonzero(mask):
        if i<=free or i+HOLD+WAIT+2>=n: continue
        e=c[i]*(1+LIM); s0=None
        for j in range(i+1,i+WAIT+1):
            if h[j]>=e: s0=j;break
        if s0 is None: free=i+WAIT-1; continue
        why='час'
        if h[s0]/e-1>=STOP: p,j,why=-STOP-FEE,s0,'стоп'
        else:
            p=None
            for j in range(s0+1,s0+HOLD+1):
                if h[j]/e-1>=STOP: p=-STOP;why='стоп';break
                if l[j]/e-1<=-TP: p=TP;why='тейк';break
                if shock is not None and shock[j] and (not losers or c[j]>e): p=1-c[j]/e;why='поштовх';break
            if p is None: p=1-c[j]/e
            p=p+fr[s0+1:j+1].sum()-FEE
        out.append((int(t[i]),int(t[j]),p,why)); free=j+COOL
    return out
SKIP=('BTCUSDT','ETHUSDT','USDCUSDT','BTCDOMUSDT'); main0=int(L.load('/tmp/bth_local/BTCUSDT.npz').index[0])
ok=lambda F:(F.f>=-0.15)&(F.qv24>3e6)
RULES={'v1 (три сетапи)':lambda F:(((F.fmin72<-0.03)&(F.f>=0)&(F.r168>=0.30))|((F.f<=-0.05)&(F.oi24>=0.15)&(F.r24>=0))|((F.r24>=0.20)&(F.oi6<=-0.10)))&ok(F),
       'v2 (S1b, OI < $11 млн)':lambda F:(F.f<=-0.05)&(F.oi24>=0.15)&(F.r24>=0)&ok(F)&(F.oiusd<1.1e7)}
VAR=[('база',None,False),('P1 BTC за год >= +1.5%: усі','b15',False),('P2 BTC за год >= +2.5%: усі','b25',False),('P3 BTC за 4 год >= +3%: усі','b4',False),
     ('P4 BTC за год >= +1.5%: лише мінусові','b15',True),('P5 альти за год >= +1.5%: усі','a15',False),('P6 альти за год >= +1.5%: лише мінусові','a15',True),
     ('(довідково) BTC за год >= +1%: усі','b10',False),('(довідково) альти за год >= +1%: лише мінусові','a10',True)]
res={(r,v[0]):[] for r in RULES for v in VAR}; freq={}
for yi,(d,name) in enumerate((('/tmp/bth_y3','2023-24'),('/tmp/bth_y2','2024-25'),('/tmp/bth_local','2025-26'))):
    btc=L.load(d+'/BTCUSDT.npz'); b1=btc.c/btc.c.shift(1)-1; b4=btc.c/btc.c.shift(4)-1
    files=[f for f in sorted(glob.glob(d+'/*.npz')) if os.path.basename(f)[:-4] not in SKIP]
    R1={}
    for fn in files:
        try: df=L.load(fn)
        except Exception: continue
        if len(df)<24*40: continue
        q=df.qv.rolling(24).sum(); R1[os.path.basename(fn)]=(df.c/df.c.shift(1)-1).where(q>3e6).astype('float32')
    med=pd.DataFrame(R1).median(axis=1); del R1
    SH={'b15':b1>=0.015,'b25':b1>=0.025,'b4':b4>=0.03,'b10':b1>=0.01,'a15':med>=0.015,'a10':med>=0.01}
    freq[name]={k:round(float(v.mean())*24*30,1) for k,v in SH.items()}
    for fn in files:
        try: df=L.load(fn)
        except Exception: continue
        if len(df)<24*40: continue
        F=L.feats(df); F['oiusd']=df.oi*df.c
        for rn,rf in RULES.items():
            m=rf(F).fillna(False).values
            if not m.any(): continue
            for vn,key,los in VAR:
                sh=SH[key].reindex(df.index).fillna(False).values if key else None
                res[(rn,vn)]+=[(yi,)+x for x in sim(df,m,sh,los) if not (yi==1 and x[0]>=main0)]
    print(name,'готово',flush=True)
print('скільки разів на місяць трапляється «поштовх» (годин):',freq)
for rn in RULES:
    print('\n===',rn)
    for vn,_,_ in VAR:
        A=pd.DataFrame(res[(rn,vn)],columns=['yi','t','tx','p','why'])
        ys=[A.p[A.yi==i].mean()*100 for i in range(3)]
        day=A.groupby(A.tx//24).p.sum()*100; k=max(1,len(day)//100)
        print('%-46s n=%4d на угоду %+.2f%% | роки %+.2f / %+.2f / %+.2f | закрито «поштовхом» %2.0f%%, стопом %2.0f%% | найгірший день %+.0f%% | серед. 1%% найгірших днів %+.0f%% | днів гірше -24%%: %d'%(
            vn,len(A),A.p.mean()*100,ys[0],ys[1],ys[2],(A.why=='поштовх').mean()*100,(A.why=='стоп').mean()*100,day.min(),day.nsmallest(k).mean(),(day<=-24).sum()))
    A=pd.DataFrame(res[(rn,'база')],columns=['yi','t','tx','p','why']); st=A[A.why=='стоп']; c=st.groupby(st.tx).size()
    print('  стопи бази: усього %d; у годину, коли стопів 3 і більше: %d (%.0f%%); 5 і більше: %d'%(len(st),c[c>=3].sum(),100*c[c>=3].sum()/len(st),c[c>=5].sum()))
