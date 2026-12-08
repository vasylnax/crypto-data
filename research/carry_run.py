"""Фандинг-керрі: лонг спот + шорт ф'ючерс (K1–K3). Три роки, годинні дані."""
import sys, glob, os; sys.path.insert(0,'research')
import bth_lib as L, numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
COST=0.003; EXIT=0.0003; MINH=24
SKIP=('USDCUSDT','BTCDOMUSDT'); main0=int(L.load('/tmp/bth_local/BTCUSDT.npz').index[0]); rows=[]; hours={}
for yi,(d,name) in enumerate((('/tmp/bth_y3','2023-24'),('/tmp/bth_y2','2024-25'),('/tmp/bth_local','2025-26'))):
    T=0
    for fn in sorted(glob.glob(d+'/*.npz')):
        sym=os.path.basename(fn)[:-4]
        if sym in SKIP: continue
        try: df=L.load(fn)
        except Exception: continue
        if len(df)<24*40 or df.sc.notna().sum()<24*30: continue
        c=df.c.values; s=df.sc.values; fr=df.fr.values; t=df.index.values; n=len(c)
        f24=pd.Series(fr).rolling(24,min_periods=24).sum().values; qv=df.qv.rolling(24).sum().values
        T=max(T,n)
        for thr,kn in ((0.0010,'K1 >= 0.10%/добу'),(0.0020,'K2 >= 0.20%/добу'),(0.0040,'K3 >= 0.40%/добу')):
            i=24
            while i<n-2:
                if yi==1 and t[i]>=main0: break
                if f24[i]>=thr and qv[i]>3e6 and np.isfinite(s[i]) and np.isfinite(c[i]):
                    j=i+1
                    while j<n-1 and (j-i<MINH or f24[j]>=EXIT) and np.isfinite(s[j]): j+=1
                    if not np.isfinite(s[j]): j-=1
                    if j<=i: i+=1; continue
                    fund=fr[i+1:j+1].sum(); basis=(s[j]/s[i]-1)-(c[j]/c[i]-1)
                    worst=(np.nanmax(c[i:j+1])/c[i]-1)                       # наскільки ф'ючерс ішов проти шорта (ризик ліквідації ноги)
                    rows.append((kn,yi,sym,int(t[i]),j-i,fund,basis,fund+basis-COST,worst)); i=j+1
                else: i+=1
    hours[yi]=T
    print(name,'готово',flush=True)
R=pd.DataFrame(rows,columns=['k','yi','sym','t','h','fund','basis','p','worst']); R.to_pickle('/tmp/carry.pkl')
for kn in sorted(R.k.unique()):
    A=R[R.k==kn]; print(kn)
    for yi,name in enumerate(('2023-24','2024-25','2025-26')):
        B=A[A.yi==yi]
        if len(B)<5: print('   %s: позицій %d'%(name,len(B))); continue
        posdays=B.h.sum()/24; yld=B.p.sum()/posdays*365/1.5*100; conc=B.h.sum()/hours[yi]
        print('   %s: позицій %4d у %3d монетах | на позицію %+.2f%% (фандинг %+.2f%%, розбіжність цін %+.2f%%, витрати -0.30%%) | тримає %.1f дн. | мінусових %2.0f%% | найгірша %+.1f%% | на задіяний капітал %+.0f%% річних | одночасно в середньому %.1f позицій | ціна йшла проти шорта більш як на 40%%: %d разів'%(
            name,len(B),B.sym.nunique(),B.p.mean()*100,B.fund.mean()*100,B.basis.mean()*100,B.h.mean()/24,(B.p<0).mean()*100,B.p.min()*100,yld,conc,(B.worst>0.4).sum()))
    top=A.groupby('sym').p.sum().sort_values(ascending=False)
    print('   найбільше дали:',{k:round(v*100,1) for k,v in top.head(6).items()},'| найгірші:',{k:round(v*100,1) for k,v in top.tail(3).items()})
