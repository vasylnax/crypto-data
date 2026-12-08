"""Чи стріляють монети перед делістингом ф'ючерсу. Делістинг = погодинні дані закінчуються раніше за загальний кінець."""
import sys, glob, os; sys.path.insert(0,'research')
import bth_lib as L, numpy as np, pandas as pd
D={}
for fn in sorted(glob.glob('/tmp/bth_local/*.npz')):
    sym=os.path.basename(fn)[:-4]
    try: df=L.load(fn)
    except Exception: continue
    if len(df)>=24*20: D[sym]=df
END=max(df.index[-1] for df in D.values()); dl={s:df for s,df in D.items() if df.index[-1]<END-72}
print('монет',len(D),'| знятих з торгів',len(dl))
def stats(df,a,b):
    """у вікні годин [a,b): найбільший ріст від закриття години до максимуму за наступні 72 год (у межах вікна)"""
    w=df[(df.index>=a)&(df.index<b)]
    if len(w)<48: return None
    c=w.c.values;h=w.h.values;best=0
    for i in range(len(c)-1):
        best=max(best,h[i+1:i+73].max()/c[i]-1)
    return best, w.c.iloc[-1]/w.c.iloc[0]-1, w.l.min()/w.c.iloc[0]-1
rows=[]
for s,df in dl.items():
    e=df.index[-1]
    r=stats(df,e-168,e+1); r14=stats(df,e-336,e-168)
    if r: rows.append((s,pd.Timestamp(int(e)*3600,unit='s').strftime('%y-%m-%d'),r[0],r[1],r[2],r14[0] if r14 else np.nan, df.qv.iloc[-168:].sum()/1e6))
R=pd.DataFrame(rows,columns=['s','end','up','chg','dd','up_prev','qv']); 
print('останні 7 днів перед зняттям (n=%d):'%len(R))
for thr in (.3,.5,1.0): print('  ріст >= +%d%% за 72 год: %.0f%% монет (за тиждень до того: %.0f%%)'%(thr*100,(R.up>=thr).mean()*100,(R.up_prev>=thr).mean()*100))
print('  медіана: найбільший ріст %+.0f%%, зміна за тиждень %+.0f%%, найглибше падіння %+.0f%%'%(R.up.median()*100,R.chg.median()*100,R.dd.median()*100))
# контроль: випадкові 7-денні вікна живих монет
rng=np.random.default_rng(1); ctl=[]
live=[s for s in D if s not in dl]
for _ in range(3000):
    s=live[rng.integers(len(live))]; df=D[s]; 
    if len(df)<400: continue
    e=df.index[rng.integers(200,len(df)-1)]; r=stats(df,e-168,e+1)
    if r: ctl.append(r[0])
ctl=np.array(ctl); print('контроль (випадковий тиждень живої монети, n=%d): +30%%: %.0f%% | +50%%: %.0f%% | +100%%: %.1f%%'%(len(ctl),(ctl>=.3).mean()*100,(ctl>=.5).mean()*100,(ctl>=1).mean()*100))
print(R.sort_values('up',ascending=False).head(25).round(2).to_string(index=False))
# профіль: після найбільшого годинного обвалу за останні 10 днів (оголошення?) — що далі
out=[]
for s,df in dl.items():
    w=df.iloc[-240:]
    if len(w)<100: continue
    r1=(w.c/w.c.shift(1)-1); i=r1.values[:-24].argmin() if len(r1)>30 else None
    if i is None or r1.values[i]>-0.08: continue
    c0=w.c.values[i]; fut=w.iloc[i+1:]
    if len(fut)<12: continue
    hi=fut.h.max()/c0-1; lo=fut.l.min()/c0-1; end=fut.c.iloc[-1]/c0-1
    # лонг після обвалу: стоп 15%, тейк 30%
    pnl=None
    for hh,ll in zip(fut.h.values,fut.l.values):
        if ll/c0-1<=-0.15: pnl=-0.15;break
        if hh/c0-1>=0.30: pnl=0.30;break
    out.append((s,r1.values[i],len(fut),hi,lo,end,pnl if pnl is not None else end))
O=pd.DataFrame(out,columns=['s','обвал','годин до кінця','макс','мін','кінець','лонг 15/30'])
print('\nпісля годинного обвалу <= -8%% (ймовірне оголошення), n=%d: макс далі медіана %+.0f%%, мін %+.0f%%, до кінця %+.0f%%'%(len(O),O['макс'].median()*100,O['мін'].median()*100,O['кінець'].median()*100))
print('  далі росла >= +30%%: %.0f%% | >= +50%%: %.0f%% | >= +100%%: %.0f%% | лонг (стоп 15, тейк 30): серед. %+.1f%%, плюсових %.0f%%'%((O['макс']>=.3).mean()*100,(O['макс']>=.5).mean()*100,(O['макс']>=1).mean()*100,O['лонг 15/30'].mean()*100,(O['лонг 15/30']>0).mean()*100))
sh=[-x for x in O['лонг 15/30']]
