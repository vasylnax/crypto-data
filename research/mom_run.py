"""Варіанти після суцільної перевірки: короткий імпульс перед сигналом (r1/r4/r6), відступ лімітки, сетапи окремо, фандинг. Три роки."""
import sys, glob, os; sys.path.insert(0,'research')
import bth_lib as L, numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
def sim(df,mask,lim=0.02,wait=6,cool=24,stop=0.08,tp=0.12,hold=72):
    idx=np.flatnonzero(mask); c=df.c.values;h=df.h.values;l=df.l.values;fr=df.fr.values;t=df.index.values;n=len(c);out=[];free=-1;tried=0
    for i in idx:
        if i<=free or i+72+wait>=n: continue
        tried+=1; e=c[i]*(1+lim); s0=None
        if lim==0: s0=i
        else:
            for j in range(i+1,i+wait+1):
                if h[j]>=e: s0=j;break
        if s0 is None: free=i+wait; continue          # лімітка не виконалась: бот знімає її і може ставити нову
        pnl=None
        for j in range(s0+1,s0+hold+1):
            if h[j]/e-1>=stop: pnl=-stop;break
            if l[j]/e-1<=-tp: pnl=tp;break
        if pnl is None: pnl=1-c[j]/e
        out.append((int(t[i]),pnl+fr[s0+1:j+1].sum()-0.001)); free=j+cool
    return out,tried
SKIP=('BTCUSDT','ETHUSDT','USDCUSDT','BTCDOMUSDT'); main0=int(L.load('/tmp/bth_local/BTCUSDT.npz').index[0])
def base(F,fmin=-0.15):
    s8=((F.fmin72<-0.03)&(F.f>=0)&(F.r168>=0.30)); s1=((F.f<=-0.05)&(F.oi24>=0.15)&(F.r24>=0)); s5=((F.r24>=0.20)&(F.oi6<=-0.10)); ok=(F.f>=fmin)&(F.qv24>3e6)
    return s8&ok,s1&ok,s5&ok
V={}
def add(name,fn,**kw): V[name]=(fn,kw)
def anyS(F,fmin=-0.15):
    a,b,c=base(F,fmin); return a|b|c
add('0 база (як зараз у боті)',lambda F:anyS(F))
for thr in (0.02,0.0,-0.015,-0.03): add('M r4 <= %+.1f%%'%(thr*100),lambda F,thr=thr:anyS(F)&(F.r4<=thr))
for thr in (0.03,0.0,-0.02): add('M r6 <= %+.1f%%'%(thr*100),lambda F,thr=thr:anyS(F)&(F.r6<=thr))
for thr in (0.0,-0.01): add('M r1 <= %+.1f%%'%(thr*100),lambda F,thr=thr:anyS(F)&(F.r1<=thr))
add('M r4 <= 0 і r1 <= 0',lambda F:anyS(F)&(F.r4<=0)&(F.r1<=0))
add('протилежне: r4 > +3% (що ми прибираємо)',lambda F:anyS(F)&(F.r4>0.03))
for lim in (0.0,0.01,0.03,0.04): add('база, відступ лімітки %d%%'%(lim*100),lambda F:anyS(F),lim=lim)
for lim in (0.0,0.01,0.03): add('M r4 <= 0, відступ %d%%'%(lim*100),lambda F:anyS(F)&(F.r4<=0),lim=lim)
add('база, чекати 12 год',lambda F:anyS(F),wait=12); add('M r4 <= 0, чекати 12 год',lambda F:anyS(F)&(F.r4<=0),wait=12)
add('база, перерва після угоди 0 год',lambda F:anyS(F),cool=0); add('база, перерва 72 год',lambda F:anyS(F),cool=72)
add('лише S8',lambda F:base(F)[0]); add('лише S1b',lambda F:base(F)[1]); add('лише S5',lambda F:base(F)[2]); add('S1b + S5 (без S8)',lambda F:base(F)[1]|base(F)[2])
add('S8 і r4 <= 0',lambda F:base(F)[0]&(F.r4<=0)); add('S1b і r4 <= 0',lambda F:base(F)[1]&(F.r4<=0)); add('S5 і r4 <= 0',lambda F:base(F)[2]&(F.r4<=0))
add('фандинг < -0.15% (зараз відсіюємо)',lambda F:anyS(F,-99)&(F.f<-0.15))
add('OI < $11 млн',lambda F:anyS(F)&(F.oiusd<1.1e7)); add('OI >= $11 млн',lambda F:anyS(F)&(F.oiusd>=1.1e7))
add('M r4 <= 0 і OI < $11 млн',lambda F:anyS(F)&(F.r4<=0)&(F.oiusd<1.1e7))
res={k:[] for k in V}; tried={k:0 for k in V}
for yi,(d,name) in enumerate((('/tmp/bth_y3','2023-24'),('/tmp/bth_y2','2024-25'),('/tmp/bth_local','2025-26'))):
    for fn in sorted(glob.glob(d+'/*.npz')):
        sym=os.path.basename(fn)[:-4]
        if sym in SKIP: continue
        try: df=L.load(fn)
        except Exception: continue
        if len(df)<24*40: continue
        F=L.feats(df); F['r6']=df.c/df.c.shift(6)-1; F['oiusd']=df.oi*df.c
        if not anyS(F,-99).any(): continue
        for k,(f,kw) in V.items():
            m=f(F).fillna(False).values
            if not m.any(): continue
            tr,n=sim(df,m,**kw)
            tr=[x for x in tr if not (yi==1 and x[0]>=main0)]
            res[k]+=[(yi,)+x for x in tr]; tried[k]+=n
    print(name,'готово',flush=True)
import pickle; pickle.dump(res,open('/tmp/mom_res.pkl','wb'))
b=None
for k,v in res.items():
    if len(v)<30: print('%-42s мало угод (%d)'%(k,len(v))); continue
    A=pd.DataFrame(v,columns=['yi','t','p']); A['half']=0
    for yi in range(3):
        m=A.yi==yi
        if m.any(): A.loc[m,'half']=2*yi+(A.t[m]>=A.t[m].median()).astype(int)
    ys=[A.p[A.yi==i].mean()*100 if (A.yi==i).any() else np.nan for i in range(3)]; ns=[int((A.yi==i).sum()) for i in range(3)]
    hp=sum(A.p[A.half==h].mean()>0 for h in range(6) if (A.half==h).any())
    tot=A.p.sum()*100
    if b is None: b=tot
    print('%-42s n=%4d (%d/%d/%d) | на угоду %+.2f%% | по роках %+.2f / %+.2f / %+.2f | плюсових %2.0f%% | плюсових піврічь %d/6 | сума %5.0f (%+.0f%% до бази) | виконано %2.0f%%'%(
        k,len(A),ns[0],ns[1],ns[2],A.p.mean()*100,ys[0],ys[1],ys[2],(A.p>0).mean()*100,hp,tot,(tot/b-1)*100,100*len(v)/max(tried[k],1)))
