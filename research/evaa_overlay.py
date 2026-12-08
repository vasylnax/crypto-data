"""Угоди користувача по EVAA на хвилинному графіку: що робила ціна перед входом і після. Час у файлі Binance — UTC+2."""
import csv, glob, gzip, json, datetime as D, numpy as np, pandas as pd
M1=open('/tmp/m1dir.txt').read().strip()
k=json.load(gzip.open(M1+'/EVAAUSDT_498696.json.gz'))['k']; K=pd.DataFrame(k,columns=['m','o','h','l','c','qv','tb']).drop_duplicates('m').set_index('m').sort_index()
f=glob.glob('/tmp/posA.YSHA/*.csv')[0]; R=list(csv.DictReader(open(f,encoding='utf-8-sig'))); C=list(R[0].keys())
P=lambda s:int((D.datetime.strptime(s,'%Y-%m-%d %H:%M:%S')-D.timedelta(hours=2)).replace(tzinfo=D.timezone.utc).timestamp()//60)
rows=[]
for r in R:
    if r[C[0]]!='EVAAUSDT': continue
    mo,mc=P(r[C[8]]),P(r[C[9]]); e=float(r[C[3]]); x=float(r[C[4]]); pnl=float(r[C[7]]); q=float(r[C[5]])
    if mo not in K.index or mo-240 not in K.index: continue
    cl=K.c; i=mo
    pre=lambda n: e/cl.get(i-n,np.nan)-1
    hi=lambda n: e/K.h.loc[i-n:i-1].max()-1
    lo=lambda n: e/K.l.loc[i-n:i-1].min()-1
    rng15=(e-K.l.loc[i-15:i-1].min())/max(K.h.loc[i-15:i-1].max()-K.l.loc[i-15:i-1].min(),1e-12)
    inbar=K.l.get(i)<=e<=K.h.get(i)
    v5=K.qv.loc[i-5:i-1].mean()/max(K.qv.loc[i-65:i-6].mean(),1)
    fut=K.loc[i:i+60]; mfe60=1-fut.l.min()/e; mae60=fut.h.max()/e-1
    held=K.loc[i:mc]; mae=held.h.max()/e-1; mfe=1-held.l.min()/e
    rows.append(dict(open=r[C[8]][5:16],mins=mc-mo,usd=round(e*q),pnl=round(pnl),got=round((e-x)/e*100,1),inbar=inbar,r5=round(pre(5)*100,1),r15=round(pre(15)*100,1),r60=round(pre(60)*100,1),r240=round(pre(240)*100,1),
                     hi60=round(hi(60)*100,1),hi240=round(hi(240)*100,1),lo15=round(lo(15)*100,1),pos15=round(rng15,2),v5=round(v5,1),mae=round(mae*100,1),mfe=round(mfe*100,1),mfe60=round(mfe60*100,1),mae60=round(mae60*100,1)))
T=pd.DataFrame(rows); pd.set_option('display.width',250); pd.set_option('display.max_rows',100)
print(T.to_string(index=False))
print('\nвхід у межах свічки цієї хвилини (перевірка часу):',T.inbar.mean().round(2))
print(T[['r5','r15','r60','r240','hi60','hi240','lo15','pos15','v5','mfe60','mae60']].describe().loc[['25%','50%','75%']].round(2).to_string())
w=T[T.pnl>0]; l=T[T.pnl<=0]
print('плюсові n=%d: медіани r5 %.1f r15 %.1f r60 %.1f hi60 %.1f pos15 %.2f | мінусові n=%d: r5 %.1f r15 %.1f r60 %.1f hi60 %.1f pos15 %.2f'%(len(w),w.r5.median(),w.r15.median(),w.r60.median(),w.hi60.median(),w.pos15.median(),len(l),l.r5.median(),l.r15.median(),l.r60.median(),l.hi60.median(),l.pos15.median()))
T.to_pickle('/tmp/evaa_trades.pkl')
