"""«Як EVAA»: шорт монети, що обвалюється після параболи (E1–E3). Три роки, годинні свічки."""
import sys, glob, os; sys.path.insert(0,'research')
import bth_lib as L, numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
FEE=0.001
def trade(c,h,l,fr,i,stop=0.15,tp=0.25,hold=24):
    e=c[i]
    for j in range(i+1,min(i+hold+1,len(c))):
        if h[j]/e-1>=stop: return -stop+fr[i+1:j+1].sum()-FEE
        if l[j]/e-1<=-tp: return tp+fr[i+1:j+1].sum()-FEE
    return 1-c[j]/e+fr[i+1:j+1].sum()-FEE
SKIP=('BTCUSDT','ETHUSDT','USDCUSDT','BTCDOMUSDT'); main0=int(L.load('/tmp/bth_local/BTCUSDT.npz').index[0]); rows=[]
for yi,(d,name) in enumerate((('/tmp/bth_y3','2023-24'),('/tmp/bth_y2','2024-25'),('/tmp/bth_local','2025-26'))):
    for fn in sorted(glob.glob(d+'/*.npz')):
        sym=os.path.basename(fn)[:-4]
        if sym in SKIP: continue
        try: df=L.load(fn)
        except Exception: continue
        if len(df)<24*30: continue
        c=df.c.values;h=df.h.values;l=df.l.values;fr=df.fr.values;t=df.index.values;n=len(c)
        qv=df.qv.rolling(24).sum().values
        H=df.h.rolling(336,min_periods=168).max().values; Lo=df.l.rolling(336,min_periods=168).min().values
        since=np.arange(n)-pd.Series(h).rolling(336,min_periods=168).apply(np.argmax,raw=True).values-(np.arange(n)-335).clip(min=0)   # годин від максимуму
        para=(H/Lo>=3)&(since<=48)&(qv>3e6)
        last={'E1':-10**9,'E2':-10**9,'E3':-10**9}; lowsince=None; peak=None
        for i in range(340,n-30):
            if yi==1 and t[i]>=main0: break
            if not np.isfinite(H[i]): continue
            dd=c[i]/H[i]-1
            for nm,thr in (('E1',-0.25),('E2',-0.40)):
                if para[i] and dd<=thr and c[i-1]/H[i-1]-1>thr and i-last[nm]>168:
                    last[nm]=i; rows.append((nm,yi,sym,int(t[i]),trade(c,h,l,fr,i),1-c[i+1]/c[i],1-c[i+4]/c[i],1-c[i+12]/c[i],1-c[i+24]/c[i],H[i]/Lo[i]))
            # E3: після -50% від максимуму параболи — відскок +20% від найнижчої ціни
            if (H[i]/Lo[i]>=3) and dd<=-0.5 and since[i]<=120 and qv[i]>3e6:
                if peak!=H[i]: peak=H[i]; lowsince=l[i]
                lowsince=min(lowsince,l[i])
                if c[i]>=lowsince*1.2 and i-last['E3']>168:
                    last['E3']=i; rows.append(('E3',yi,sym,int(t[i]),trade(c,h,l,fr,i),1-c[i+1]/c[i],1-c[i+4]/c[i],1-c[i+12]/c[i],1-c[i+24]/c[i],H[i]/Lo[i]))
            else: peak=None
    print(name,'готово',flush=True)
R=pd.DataFrame(rows,columns=['rule','yi','sym','t','p','f1','f4','f12','f24','mult']); R.to_pickle('/tmp/collapse.pkl')
for nm,ttl in (('E1','перше закриття на -25% від максимуму параболи'),('E2','перше закриття на -40%'),('E3','після -50%: шорт на відскоку +20% від дна')):
    A=R[R.rule==nm]
    if len(A)<20: print(nm,'мало подій',len(A)); continue
    ys=[A.p[A.yi==i].mean()*100 if (A.yi==i).any() else np.nan for i in range(3)]; ns=[int((A.yi==i).sum()) for i in range(3)]
    print('%s %-46s подій %3d (%d/%d/%d) | шорт стоп 15/тейк 25/24 год: %+.2f%% ±%.2f | роки %+.2f / %+.2f / %+.2f | плюсових %2.0f%% | рух у наш бік через 1/4/12/24 год: %+.1f / %+.1f / %+.1f / %+.1f%% (медіана за 24 год %+.1f%%)'%(
        nm,ttl,len(A),ns[0],ns[1],ns[2],A.p.mean()*100,A.p.std()/np.sqrt(len(A))*100,ys[0],ys[1],ys[2],(A.p>0).mean()*100,A.f1.mean()*100,A.f4.mean()*100,A.f12.mean()*100,A.f24.mean()*100,A.f24.median()*100))
    B=A[A.mult>=6]
    if len(B)>=15: print('     лише великі параболи (>= 6x): подій %d, шорт %+.2f%%, плюсових %.0f%%, за 24 год %+.1f%%'%(len(B),B.p.mean()*100,(B.p>0).mean()*100,B.f24.mean()*100))
