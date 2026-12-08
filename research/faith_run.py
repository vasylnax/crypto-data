"""Чесна модель бота (одна лімітка на 6 год, потім нова спроба) проти старої моделі тесту (нова лімітка щогодини «заднім числом»)
і чесні варіанти входу: лімітка, що опускається за ціною; перевиставлення щогодини; вхід по ринку. Три роки."""
import sys, glob, os; sys.path.insert(0,'research')
import bth_lib as L, numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
STOP,TP,HOLD,COOL,FEE=0.08,0.12,72,24,0.001
def exit_(c,h,l,fr,e,s0):
    for j in range(s0+1,s0+HOLD+1):
        if h[j]/e-1>=STOP: return -STOP+fr[s0+1:j+1].sum()-FEE,j
        if l[j]/e-1<=-TP: return TP+fr[s0+1:j+1].sum()-FEE,j
    return 1-c[j]/e+fr[s0+1:j+1].sum()-FEE,j
def sim(df,mask,mode,lim=0.02,wait=6):
    c=df.c.values;o=df.o.values;h=df.h.values;l=df.l.values;fr=df.fr.values;t=df.index.values;n=len(c);out=[];free=-1
    idx=np.flatnonzero(mask); pos=0
    while pos<len(idx):
        i=idx[pos]; pos+=1
        if i<=free or i+HOLD+wait+2>=n: continue
        s0=None; e=None; first=True
        if mode=='old':                                   # стара модель: якщо не виконалась — «наче» ставили ще й наступної години
            e=c[i]*(1+lim)
            for j in range(i+1,i+wait+1):
                if h[j]>=e: s0=j;break
            if s0 is None: continue
        elif mode=='single':                              # як живий бот: одна лімітка, wait годин, потім вільно
            e=c[i]*(1+lim)
            for j in range(i+1,i+wait+1):
                if h[j]>=e: s0=j;break
            if s0 is None: free=i+wait-1; continue
        elif mode=='market':
            s0=i; e=c[i]
        elif mode=='trail':                               # лімітка опускається за найнижчим закриттям; живе wait годин після останньої години із сигналом
            lo=c[i]; last=i; j=i+1
            while j<n-HOLD-2 and j<=last+wait:
                e=lo*(1+lim)
                if h[j]>=e: s0=j;break
                if mask[j]: last=j
                lo=min(lo,c[j]); j+=1
            if s0 is None: free=j-1; continue
        elif mode=='rean':                                # щогодини нова лімітка +lim від останнього закриття, поки сигнал горить
            j=i+1; last=i
            while j<n-HOLD-2 and j<=last+1:
                e=c[j-1]*(1+lim)
                if h[j]>=e: s0=j;break
                if mask[j]: last=j
                j+=1
            if s0 is None: free=j-1; continue
        if mode!='market' and h[s0]/e-1>=STOP: p,j=-STOP-FEE,s0      # у годину входу ціна пішла далі до стопа: стоп спрацював одразу
        else: p,j=exit_(c,h,l,fr,e,s0)
        out.append((int(t[i]),p,s0-i)); free=j+COOL
    return out
SKIP=('BTCUSDT','ETHUSDT','USDCUSDT','BTCDOMUSDT'); main0=int(L.load('/tmp/bth_local/BTCUSDT.npz').index[0])
def setup(F):
    s8=((F.fmin72<-0.03)&(F.f>=0)&(F.r168>=0.30)); s1=((F.f<=-0.05)&(F.oi24>=0.15)&(F.r24>=0)); s5=((F.r24>=0.20)&(F.oi6<=-0.10)); ok=(F.f>=-0.15)&(F.qv24>3e6)
    return (s8|s1|s5)&ok
V=[('стара модель тесту (на неї я спирався)','old',{}),('ЧЕСНА: бот як є (одна лімітка +2%, 6 год)','single',{}),('вхід по ринку одразу','market',{}),
   ('лімітка +1%, 6 год','single',{'lim':0.01}),('лімітка +2%, 12 год','single',{'wait':12}),
   ('лімітка опускається за ціною, +2%, 6 год','trail',{}),('лімітка опускається, +2%, 12 год','trail',{'wait':12}),('лімітка опускається, +3%, 12 год','trail',{'lim':0.03,'wait':12}),
   ('лімітка опускається, +1%, 6 год','trail',{'lim':0.01}),('перевиставляти щогодини +2%','rean',{}),('перевиставляти щогодини +1%','rean',{'lim':0.01}),('перевиставляти щогодини +3%','rean',{'lim':0.03})]
res={v[0]:[] for v in V}
for yi,(d,name) in enumerate((('/tmp/bth_y3','2023-24'),('/tmp/bth_y2','2024-25'),('/tmp/bth_local','2025-26'))):
    for fn in sorted(glob.glob(d+'/*.npz')):
        sym=os.path.basename(fn)[:-4]
        if sym in SKIP: continue
        try: df=L.load(fn)
        except Exception: continue
        if len(df)<24*40: continue
        m=setup(L.feats(df)).fillna(False).values
        if not m.any(): continue
        for nm,mode,kw in V:
            res[nm]+=[(yi,)+x for x in sim(df,m,mode,**kw) if not (yi==1 and x[0]>=main0)]
    print(name,'готово',flush=True)
import pickle; pickle.dump(res,open('/tmp/faith_res.pkl','wb'))
for nm,v in res.items():
    A=pd.DataFrame(v,columns=['yi','t','p','delay']); A['half']=0
    for yi in range(3):
        m=A.yi==yi; A.loc[m,'half']=2*yi+(A.t[m]>=A.t[m].median()).astype(int)
    ys=[A.p[A.yi==i].mean()*100 for i in range(3)]; ns=[int((A.yi==i).sum()) for i in range(3)]; hp=sum(A.p[A.half==k].mean()>0 for k in range(6))
    se=A.p.std()/np.sqrt(len(A))*100
    print('%-44s n=%4d (%d/%d/%d) | на угоду %+.2f%% ±%.2f | роки %+.2f / %+.2f / %+.2f | плюсових %2.0f%% | піврічь у плюсі %d/6 | сума %5.0f'%(nm,len(A),ns[0],ns[1],ns[2],A.p.mean()*100,se,ys[0],ys[1],ys[2],(A.p>0).mean()*100,hp,A.p.sum()*100))
