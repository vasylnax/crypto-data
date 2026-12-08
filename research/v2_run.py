"""Чесна модель бота: фільтр за розміром OI та комбінації із сетапами. Три роки, піврічя."""
import sys, glob, os; sys.path.insert(0,'research')
import bth_lib as L, numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
src=open('research/faith_run.py').read(); exec(src[src.index('STOP,TP'):src.index("SKIP=(")])
SKIP=('BTCUSDT','ETHUSDT','USDCUSDT','BTCDOMUSDT'); main0=int(L.load('/tmp/bth_local/BTCUSDT.npz').index[0])
def parts(F):
    s8=((F.fmin72<-0.03)&(F.f>=0)&(F.r168>=0.30)); s1=((F.f<=-0.05)&(F.oi24>=0.15)&(F.r24>=0)); s5=((F.r24>=0.20)&(F.oi6<=-0.10)); ok=(F.f>=-0.15)&(F.qv24>3e6)
    return s8&ok,s1&ok,s5&ok
V={}
V['бот як є']=lambda F,P:P[0]|P[1]|P[2]
for x in (3,5,8,11,15,25,50): V['OI < $%d млн'%x]=lambda F,P,x=x:(P[0]|P[1]|P[2])&(F.oiusd<x*1e6)
for a,b in ((0,5),(5,11),(11,25),(25,1e6)): V['OI від $%d до $%s млн'%(a,'∞' if b>1e5 else int(b))]=lambda F,P,a=a,b=b:(P[0]|P[1]|P[2])&(F.oiusd>=a*1e6)&(F.oiusd<b*1e6)
V['OI нижче медіани ринку на цю дату']=lambda F,P:(P[0]|P[1]|P[2])&(F.oirank<0.5)
V['OI у нижніх 2/3 ринку на цю дату']=lambda F,P:(P[0]|P[1]|P[2])&(F.oirank<0.667)
V['OI у верхній третині ринку']=lambda F,P:(P[0]|P[1]|P[2])&(F.oirank>=0.667)
V['обсяг < $50 млн на добу (контроль: це не про обсяг?)']=lambda F,P:(P[0]|P[1]|P[2])&(F.qv24<5e7)
V['обсяг >= $50 млн на добу']=lambda F,P:(P[0]|P[1]|P[2])&(F.qv24>=5e7)
V['OI < $11 млн: лише S8']=lambda F,P:P[0]&(F.oiusd<1.1e7); V['OI < $11 млн: лише S1b']=lambda F,P:P[1]&(F.oiusd<1.1e7); V['OI < $11 млн: лише S5']=lambda F,P:P[2]&(F.oiusd<1.1e7)
V['OI < $11 млн, без S8']=lambda F,P:(P[1]|P[2])&(F.oiusd<1.1e7)
V['OI < $11 млн, вхід по ринку']=('market',lambda F,P:(P[0]|P[1]|P[2])&(F.oiusd<1.1e7))
V['OI < $11 млн, лімітка опускається']=('trail',lambda F,P:(P[0]|P[1]|P[2])&(F.oiusd<1.1e7))
V['OI < $11 млн і за 3 доби < +28%']=lambda F,P:(P[0]|P[1]|P[2])&(F.oiusd<1.1e7)&(F.r72<0.28)
res={k:[] for k in V}
for yi,(d,name) in enumerate((('/tmp/bth_y3','2023-24'),('/tmp/bth_y2','2024-25'),('/tmp/bth_local','2025-26'))):
    # ранг OI серед монет на кожну добу (без підглядання: за вчорашнім днем)
    med={}; allo=[]
    files=[f for f in sorted(glob.glob(d+'/*.npz')) if os.path.basename(f)[:-4] not in SKIP]
    cache={}
    for fn in files:
        try: df=L.load(fn)
        except Exception: continue
        if len(df)<24*40: continue
        ou=(df.oi*df.c); dd=ou.groupby(ou.index//24).last(); allo.append(dd.rename(os.path.basename(fn)[:-4]))
    OD=pd.concat(allo,axis=1); RK=OD.rank(axis=1,pct=True).shift(1)
    for fn in files:
        sym=os.path.basename(fn)[:-4]
        try: df=L.load(fn)
        except Exception: continue
        if len(df)<24*40: continue
        F=L.feats(df); F['oiusd']=df.oi*df.c; F['oirank']=RK[sym].reindex(F.index//24).values if sym in RK else np.nan
        P=parts(F)
        if not (P[0]|P[1]|P[2]).any(): continue
        for k,f in V.items():
            mode,f=(f if isinstance(f,tuple) else ('single',f))
            m=f(F,P).fillna(False).values
            if m.any(): res[k]+=[(yi,)+x for x in sim(df,m,mode) if not (yi==1 and x[0]>=main0)]
    print(name,'готово',flush=True)
import pickle; pickle.dump(res,open('/tmp/v2_res.pkl','wb'))
for nm,v in res.items():
    if len(v)<50: print('%-52s мало (%d)'%(nm,len(v))); continue
    A=pd.DataFrame(v,columns=['yi','t','p','delay']); A['half']=0
    for yi in range(3):
        m=A.yi==yi
        if m.any(): A.loc[m,'half']=2*yi+(A.t[m]>=A.t[m].median()).astype(int)
    ys=[A.p[A.yi==i].mean()*100 if (A.yi==i).any() else np.nan for i in range(3)]; ns=[int((A.yi==i).sum()) for i in range(3)]; hp=sum(A.p[A.half==k].mean()>0 for k in range(6) if (A.half==k).any())
    print('%-52s n=%4d (%d/%d/%d) | на угоду %+.2f%% ±%.2f | роки %+.2f / %+.2f / %+.2f | плюсових %2.0f%% | піврічь у плюсі %d/6 | сума %5.0f'%(nm,len(A),ns[0],ns[1],ns[2],A.p.mean()*100,A.p.std()/np.sqrt(len(A))*100,ys[0],ys[1],ys[2],(A.p>0).mean()*100,hp,A.p.sum()*100))
