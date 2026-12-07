"""Шорт-сетапи з хеджем: шорт монети + лонг BTC на ту саму суму, закриваються разом. Вхід ліміткою +2%. Порівняння з варіантом без хеджу."""
import sys, glob, os; sys.path.insert(0,'research')
import bth_lib as L, numpy as np, pandas as pd
btc=L.load('/tmp/bth_local/BTCUSDT.npz'); bc=btc.c
def sim(df,mask,stop=0.08,tp=0.12,hold=72,cool=24,lim=0.02,limwait=6):
    idx=np.flatnonzero(mask.values); c=df.c.values; h=df.h.values; l=df.l.values; fr=df.fr.values; t=df.index.values; n=len(c); out=[]; free=-1
    for i in idx:
        if i<=free or i+hold+limwait>=n: continue
        e=c[i]*(1+lim); s0=None
        for j in range(i+1,i+limwait+1):
            if h[j]>=e: s0=j; break
        if s0 is None: continue
        pnl=None; j=s0
        for j in range(s0+1,s0+hold+1):
            if h[j]/e-1>=stop: pnl=-stop; break
            if l[j]/e-1<=-tp: pnl=tp; break
        if pnl is None: pnl=-(c[j]/e-1)
        b0=bc.get(t[s0]); b1=bc.get(t[j])
        hb=(b1/b0-1) if (b0 and b1 and b0==b0 and b1==b1) else 0.0
        out.append((t[i],pnl+fr[s0+1:j+1].sum()-0.001, hb-0.001)); free=j+cool
    return out
S={'S8':lambda F:(F.fmin72<-0.03)&(F.f>=0)&(F.r168>=0.30),'S1b':lambda F:(F.f<=-0.05)&(F.oi24>=0.15)&(F.r24>=0),'S5':lambda F:(F.r24>=0.20)&(F.oi6<=-0.10),
   'будь-яка година':lambda F:F.qv24>0}
res={}
for fn in sorted(glob.glob('/tmp/bth_local/*.npz')):
    sym=os.path.basename(fn)[:-4]
    if sym in ('BTCUSDT','ETHUSDT','USDCUSDT','BTCDOMUSDT'): continue
    try: df=L.load(fn)
    except Exception: continue
    if len(df)<24*40: continue
    F=L.feats(df); liq=F.qv24>3e6
    for sn,fm in S.items():
        m=(fm(F)&liq).fillna(False)
        if m.any():
            tr=sim(df,m)
            if tr: res.setdefault(sn,[]).extend(tr)
allt=[]
for sn,v in res.items():
    t=pd.DataFrame(v,columns=['t','alt','btc']); t['hedged']=t.alt+t.btc; t['m']=t.t//720
    if sn!='будь-яка година': allt.append(t)
    for col,name in (('alt','без хеджу'),('hedged','з хеджем BTC')):
        mm=t.groupby('m')[col].mean(); mc=t.groupby('m').size(); mm=mm[mc>=5]; ms=t.groupby('m')[col].sum()
        print(f'{sn:16s} {name:14s} угод={len(t):6d} сер={t[col].mean()*100:+5.2f}% розкид={t[col].std()*100:4.1f}% сер/розкид={t[col].mean()/t[col].std():+.3f} він {(t[col]>0).mean():.2f} | міс+ {int((mm>0).sum())}/{len(mm)} | найгірший міс (сума) {ms.min()*100:+.0f}% найкращий {ms.max()*100:+.0f}%')
A=pd.concat(allt); A['hedged']=A.alt+A.btc
print('\nТри сетапи разом, по місяцях (сума % на угоду однакового розміру; угод):')
g=A.groupby('m').agg(n=('alt','size'),alt=('alt','sum'),hedged=('hedged','sum'))
g.index=[(pd.Timestamp('1970-01-01')+pd.Timedelta(hours=int(i)*720)).strftime('%Y-%m') for i in g.index]
print((g.assign(alt=(g.alt*100).round(0),hedged=(g.hedged*100).round(0))).T.to_string())
# одночасність: скільки угод відкрито водночас і найгірший день
A['day']=A.t//24; d=A.groupby('day').agg(n=('alt','size'),alt=('alt','sum'),hedged=('hedged','sum'))
print('угод на день: медіана',d.n.median(),'90%',d.n.quantile(.9),'макс',d.n.max(),'| найгірший день (сума): без хеджу %.0f%%, з хеджем %.0f%%'%(d.alt.min()*100,d.hedged.min()*100))
