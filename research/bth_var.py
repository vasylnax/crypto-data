"""Варіанти ведення шорт-сетапів S8/S1b/S5 на погодинних даних: фільтр фандингу, вхід ліміткою вище, перенос стопа в нуль, інші стоп/тейк."""
import sys, glob, os; sys.path.insert(0,'research')
import bth_lib as L, numpy as np, pandas as pd
def sim(df,mask,stop=0.08,tp=0.12,hold=72,cool=24,lim=0.0,limwait=6,be=None):
    idx=np.flatnonzero(mask.values); c=df.c.values; h=df.h.values; l=df.l.values; fr=df.fr.values; t=df.index.values; n=len(c); out=[]; free=-1
    for i in idx:
        if i<=free or i+hold+limwait>=n: continue
        e=c[i]; s0=i
        if lim>0:
            e=c[i]*(1+lim); s0=None
            for j in range(i+1,i+limwait+1):
                if h[j]>=e: s0=j; break
            if s0 is None: continue
        st=stop; pnl=None; j=s0
        for j in range(s0+1,s0+hold+1):
            hh=h[j]/e-1; ll=l[j]/e-1
            if hh>=st: pnl=-st; break
            if ll<=-tp: pnl=tp; break
            if be is not None and ll<=-be: st=0.0
        if pnl is None: pnl=-(c[j]/e-1)
        fund=fr[s0+1:j+1].sum()
        out.append((t[i],pnl,fund,pnl+fund-0.001)); free=j+cool
    return out
V={'база 8/12':{}, 'вхід ліміткою +2%':{'lim':0.02}, 'вхід ліміткою +4%':{'lim':0.04}, 'стоп у нуль після -4%':{'be':0.04}, 'стоп у нуль після -6%':{'be':0.06},
   'стоп 6 / тейк 12':{'stop':0.06}, 'стоп 10 / тейк 15':{'stop':0.10,'tp':0.15}, 'стоп 12 / тейк 12':{'stop':0.12}, 'стоп 8 / тейк 8':{'tp':0.08}, 'до 24 годин':{'hold':24}, 'до 7 діб':{'hold':168},
   'ліміт +2% і стоп у нуль -4%':{'lim':0.02,'be':0.04}}
S={'S8':lambda F:(F.fmin72<-0.03)&(F.f>=0)&(F.r168>=0.30), 'S8 м\'якше (фанд>=-0.01)':lambda F:(F.fmin72<-0.03)&(F.f>=-0.01)&(F.r168>=0.30),
   'S1b усі':lambda F:(F.f<=-0.05)&(F.oi24>=0.15)&(F.r24>=0), 'S1b фанд -0.05..-0.15':lambda F:(F.f<=-0.05)&(F.f>-0.15)&(F.oi24>=0.15)&(F.r24>=0), 'S1b фанд<-0.15':lambda F:(F.f<=-0.15)&(F.oi24>=0.15)&(F.r24>=0),
   'S5':lambda F:(F.r24>=0.20)&(F.oi6<=-0.10)}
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
        if not m.any(): continue
        for vn,kw in (V.items() if sn in ('S8','S1b усі','S5') else [('база 8/12',{})]):
            tr=sim(df,m,**kw)
            if tr: res.setdefault((sn,vn),[]).extend(tr)
mid=int(np.median([x[0] for x in res[('S1b усі','база 8/12')]]))
for (sn,vn),v in res.items():
    t=pd.DataFrame(v,columns=['t','pnl','fund','net']); o=t[t.t<mid]; w=t[t.t>=mid]; t['m']=t.t//720; mm=t.groupby('m').net.mean(); mc=t.groupby('m').size(); mm=mm[mc>=5]
    f=lambda z: f'{z.net.mean()*100:+5.2f}/{(z.net>0).mean():.2f}({len(z)})' if len(z)>=20 else '   —   '
    print(f'{sn:24s} {vn:28s} угод={len(t):5d} сер={t.net.mean()*100:+5.2f}% (ціна {t.pnl.mean()*100:+5.2f} фанд {t.fund.mean()*100:+5.2f}) він {(t.net>0).mean():.2f} | 1п {f(o)} 2п {f(w)} | міс+ {int((mm>0).sum())}/{len(mm)}')
