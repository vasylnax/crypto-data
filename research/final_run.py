"""Підсумкова чесна таблиця: кожен сетап × розмір OI × спосіб входу, три роки. Модель: одна заявка, стоп у годину входу враховано."""
import sys, glob, os; sys.path.insert(0,'research')
import bth_lib as L, numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
src=open('research/faith_run.py').read(); exec(src[src.index('STOP,TP'):src.index("SKIP=(")])
SKIP=('BTCUSDT','ETHUSDT','USDCUSDT','BTCDOMUSDT'); main0=int(L.load('/tmp/bth_local/BTCUSDT.npz').index[0])
ok=lambda F:(F.f>=-0.15)&(F.qv24>3e6)
S={'S8':lambda F:(F.fmin72<-0.03)&(F.f>=0)&(F.r168>=0.30)&ok(F),'S1b':lambda F:(F.f<=-0.05)&(F.oi24>=0.15)&(F.r24>=0)&ok(F),'S5':lambda F:(F.r24>=0.20)&(F.oi6<=-0.10)&ok(F)}
S['усі три']=lambda F:S['S8'](F)|S['S1b'](F)|S['S5'](F)
V={}
for sn in ('усі три','S1b','S8','S5'):
    for on,of in (('будь-який OI',lambda F:F.oiusd>-1),('OI < $11 млн',lambda F:F.oiusd<1.1e7),('OI >= $11 млн',lambda F:F.oiusd>=1.1e7)):
        for mode,mn in (('market','ринок'),('single','лімітка +2%')):
            V['%-8s | %-13s | %s'%(sn,on,mn)]=(mode,lambda F,sn=sn,of=of:S[sn](F)&of(F))
# стійкість S1b до порогів (OI < $11 млн, ринок)
for fthr in (-0.03,-0.05,-0.08,-0.10): V['S1b пороги: фандинг <= %.2f%%'%fthr]=('market',lambda F,x=fthr:(F.f<=x)&(F.oi24>=0.15)&(F.r24>=0)&ok(F)&(F.oiusd<1.1e7))
for othr in (0.05,0.10,0.15,0.25,0.40): V['S1b пороги: OI за добу >= +%d%%'%(othr*100)]=('market',lambda F,x=othr:(F.f<=-0.05)&(F.oi24>=x)&(F.r24>=0)&ok(F)&(F.oiusd<1.1e7))
V['S1b без умови OI за добу']=('market',lambda F:(F.f<=-0.05)&(F.r24>=0)&ok(F)&(F.oiusd<1.1e7))
V['S1b без умови «ціна не падає»']=('market',lambda F:(F.f<=-0.05)&(F.oi24>=0.15)&ok(F)&(F.oiusd<1.1e7))
V['S1b, фандинг < -0.15% теж брати']=('market',lambda F:(F.f<=-0.05)&(F.oi24>=0.15)&(F.r24>=0)&(F.qv24>3e6)&(F.oiusd<1.1e7))
V['контроль: шорт будь-коли, OI < $11 млн']=('market',lambda F:(F.qv24>3e6)&(F.oiusd<1.1e7)&(F.index%53==0))
V['контроль: шорт будь-коли, будь-який OI']=('market',lambda F:(F.qv24>3e6)&(F.index%53==0))
res={k:[] for k in V}
for yi,(d,name) in enumerate((('/tmp/bth_y3','2023-24'),('/tmp/bth_y2','2024-25'),('/tmp/bth_local','2025-26'))):
    for fn in sorted(glob.glob(d+'/*.npz')):
        sym=os.path.basename(fn)[:-4]
        if sym in SKIP: continue
        try: df=L.load(fn)
        except Exception: continue
        if len(df)<24*40: continue
        F=L.feats(df); F['oiusd']=df.oi*df.c
        for k,(mode,f) in V.items():
            m=pd.Series(f(F),index=F.index).fillna(False).values
            if m.any(): res[k]+=[(yi,)+x for x in sim(df,m,mode) if not (yi==1 and x[0]>=main0)]
    print(name,'готово',flush=True)
import pickle; pickle.dump(res,open('/tmp/final_res.pkl','wb'))
for nm,v in res.items():
    if len(v)<50: print('%-46s мало (%d)'%(nm,len(v))); continue
    A=pd.DataFrame(v,columns=['yi','t','p','delay']); A['half']=0
    for yi in range(3):
        m=A.yi==yi
        if m.any(): A.loc[m,'half']=2*yi+(A.t[m]>=A.t[m].median()).astype(int)
    ys=[A.p[A.yi==i].mean()*100 if (A.yi==i).any() else np.nan for i in range(3)]; ns=[int((A.yi==i).sum()) for i in range(3)]; hp=sum(A.p[A.half==k].mean()>0 for k in range(6) if (A.half==k).any())
    se=A.p.std()/np.sqrt(len(A))*100
    print('%-46s n=%5d (%d/%d/%d) | на угоду %+.2f%% ±%.2f (t=%.1f) | роки %+.2f / %+.2f / %+.2f | плюсових %2.0f%% | піврічь + %d/6 | сума %5.0f'%(nm,len(A),ns[0],ns[1],ns[2],A.p.mean()*100,se,A.p.mean()*100/se,ys[0],ys[1],ys[2],(A.p>0).mean()*100,hp,A.p.sum()*100))
