"""Лімітка +2%: результат залежно від того, через скільки годин вона виконалась, і чи був сигнал ще чинний. Три роки. Після перегляду, не гіпотеза."""
import sys, glob, os; sys.path.insert(0,'research')
import bth_lib as L, numpy as np, pandas as pd
def sim(df,mask,stop=0.08,tp=0.12,hold=72,cool=24,lim=0.02,limwait=12):
    idx=np.flatnonzero(mask); c=df.c.values;h=df.h.values;l=df.l.values;fr=df.fr.values;n=len(c);out=[];free=-1
    for i in idx:
        if i<=free or i+72+limwait>=n: continue
        e=c[i]*(1+lim); s0=None
        for j in range(i+1,i+limwait+1):
            if h[j]>=e: s0=j;break
        if s0 is None: continue
        pnl=None
        for j in range(s0+1,s0+hold+1):
            if h[j]/e-1>=stop: pnl=-stop;break
            if l[j]/e-1<=-tp: pnl=tp;break
        if pnl is None: pnl=1-c[j]/e
        still=bool(mask[max(i,s0-1)])                      # чи сигнал ще горів у годину перед виконанням
        lowbefore=l[i+1:s0+1].min()/c[i]-1 if s0>i else 0   # наскільки ціна спершу впала, перш ніж піднятись до лімітки
        out.append((s0-i,pnl+fr[s0+1:j+1].sum()-0.001,still,lowbefore)); free=j+cool
    return out
rows=[]
for d,name in (('/tmp/bth_y3','2023-24'),('/tmp/bth_y2','2024-25'),('/tmp/bth_local','2025-26')):
    for fn in sorted(glob.glob(d+'/*.npz')):
        sym=os.path.basename(fn)[:-4]
        if sym in ('BTCUSDT','ETHUSDT','USDCUSDT','BTCDOMUSDT'): continue
        try: df=L.load(fn)
        except Exception: continue
        if len(df)<24*40: continue
        F=L.feats(df)
        m=((((F.fmin72<-0.03)&(F.f>=0)&(F.r168>=0.30))|((F.f<=-0.05)&(F.oi24>=0.15)&(F.r24>=0))|((F.r24>=0.20)&(F.oi6<=-0.10)))&(F.f>=-0.15)&(F.qv24>3e6)).fillna(False).values
        if m.any(): rows+=[(name,)+x for x in sim(df,m)]
R=pd.DataFrame(rows,columns=['y','delay','p','still','low'])
def line(nm,m):
    s='%-44s'%nm
    for y in ('2023-24','2024-25','2025-26'):
        x=R[m&(R.y==y)]; s+=' | %s %+.2f%% (n=%d)'%(y,x.p.mean()*100 if len(x) else 0,len(x))
    x=R[m]; print(s+' | разом %+.2f%%'%(x.p.mean()*100))
line('виконалась за 1 год',R.delay==1); line('за 2–3 год',(R.delay>=2)&(R.delay<=3)); line('за 4–6 год',(R.delay>=4)&(R.delay<=6)); line('за 7–12 год (зараз бот уже зняв би)',R.delay>=7)
print(); W=R[R.delay<=6]
def line2(nm,m):
    s='%-44s'%nm
    for y in ('2023-24','2024-25','2025-26'):
        x=W[m&(W.y==y)]; s+=' | %s %+.2f%% (n=%d)'%(y,x.p.mean()*100 if len(x) else 0,len(x))
    x=W[m]; print(s+' | разом %+.2f%%'%(x.p.mean()*100))
line2('усі в межах 6 год (як зараз)',W.p>-9); line2('сигнал ще горів перед виконанням',W.still); line2('сигнал уже згас перед виконанням',~W.still&(W.delay>1))
line2('ціна спершу впала на 3%+, потім дійшла',W.low<=-0.03); line2('ціна не падала на 3% перед виконанням',W.low>-0.03)
