"""Лонг по серійних кандидатах (список /watch): чи є плюс при вході зі стопом. Варіанти задані наперед."""
import sys, glob, os; sys.path.insert(0,'research')
import bth_lib as L, numpy as np, pandas as pd
def sim(df,idx,stop,trail,hold,entry='mkt',brk=None,cool=72):
    c=df.c.values;h=df.h.values;l=df.l.values;fr=df.fr.values;t=df.index.values;n=len(c);out=[];free=-1
    for i in idx:
        if i<=free or i+hold+25>=n: continue
        s0=i;e=c[i]
        if entry=='brk':                      # стоп-ордер на купівлю вище максимуму 72 год, чекаємо 24 год
            e=brk[i]*1.01;s0=None
            if not np.isfinite(e) or e<=c[i]: continue
            for j in range(i+1,i+25):
                if h[j]>=e: s0=j;break
            if s0 is None:
                free=i+int(os.environ.get('BLOCK','71')); continue       # чесна модель: як паперовий облік у боті (72 год на монету)
        elif entry=='dip':                    # лімітка -5% від ціни сигналу, чекаємо 24 год
            e=c[i]*0.95;s0=None
            for j in range(i+1,i+25):
                if l[j]<=e: s0=j;break
            if s0 is None:
                free=i+int(os.environ.get('BLOCK','71')); continue
        pk=e;pnl=None;j=s0
        for j in range(s0+1,s0+hold+1):
            if l[j]<=e*(1-stop): pnl=-stop;break
            if trail and pk>=e*1.15 and l[j]<=pk*(1-trail): pnl=pk*(1-trail)/e-1;break
            pk=max(pk,h[j])
        if pnl is None: pnl=c[j]/e-1
        out.append((t[i],pnl-fr[s0+1:j+1].sum()-0.001));free=j+cool
    return out
DATA={}
for fn in sorted(glob.glob(os.environ.get('BTH','/tmp/bth_local')+'/*.npz')):
    sym=os.path.basename(fn)[:-4]
    if sym in ('BTCUSDT','ETHUSDT','USDCUSDT','BTCDOMUSDT'): continue
    try: df=L.load(fn)
    except Exception: continue
    if len(df)<24*40: continue
    F=L.feats(df);c=df.c
    fmax=df.h[::-1].rolling(72,min_periods=72).max()[::-1].shift(-1);up72=fmax/c-1
    F['oi72']=df.oi/df.oi.shift(72)-1;F['rng72']=df.h.rolling(72).max()/df.l.rolling(72).min()-1;F['hi72']=df.h.rolling(72).max()
    F['hasspot']=df.sc.notna().astype(float);F['from_lo']=c/df.l.rolling(2160,min_periods=24).min()-1
    y=((up72>=1.0)&(F.r24.fillna(0)<0.2)).values;t=F.index.values;st=[];last=-10**9
    for i in np.flatnonzero(y):
        if t[i]-last>168: st.append(t[i])
        last=t[i]
    sa=np.array(st)+72                        # ракета «відома» через 72 год після старту
    F['ser']=[int(((sa<x-96)&(sa>=x-2160)).any()) if len(sa) else 0 for x in t]
    DATA[sym]=(df,F)
mid=int(np.median(np.concatenate([F.index.values[::50] for _,F in DATA.values()])))
A=lambda F:(F.hasspot==0)&(F.oi72>0.3)&(F.from_lo>1.0); B=lambda F:(F.oi72>0.3)&(F.rng72>0.4)
def run(name,cond,**kw):
    tr=[]
    for sym,(df,F) in DATA.items():
        m=(cond(F)&(F.qv24>3e6)).fillna(False).values
        if m.any(): tr+=sim(df,np.flatnonzero(m),brk=F.hi72.values,**kw)
    if len(tr)<30: print('  %-52s мало угод (%d)'%(name,len(tr)));return
    t=np.array([x[0] for x in tr]);p=np.array([x[1] for x in tr]);ps=np.sort(p);k=max(1,len(p)//100)
    a=p[t<mid];b=p[t>=mid]
    print('  %-52s n=%4d серед. %+.2f%% | плюсових %2.0f%% | без топ-1%% %+.2f%% | 1п %+.2f%% (n=%d) | 2п %+.2f%% (n=%d)'%(name,len(p),p.mean()*100,(p>0).mean()*100,ps[:-k].mean()*100,a.mean()*100,len(a),b.mean()*100,len(b)))
SER=lambda F:(A(F)|B(F))&(F.ser==1)
for nm,cond in (('серійні A/B',SER),('несерійні A/B (контроль)',lambda F:(A(F)|B(F))&(F.ser==0))):
    print(nm)
    run('ринок, стоп 10%, трейл 25%, 7 днів',cond,stop=.10,trail=.25,hold=168)
    run('ринок, стоп 15%, трейл 30%, 7 днів',cond,stop=.15,trail=.30,hold=168)
    run('ринок, стоп 10%, без трейлу, 72 год',cond,stop=.10,trail=0,hold=72)
    run('пробій макс. 72 год +1%, стоп 10%, трейл 25%',cond,stop=.10,trail=.25,hold=168,entry='brk')
    run('пробій макс. 72 год +1%, стоп 15%, трейл 30%',cond,stop=.15,trail=.30,hold=168,entry='brk')
    run('лімітка -5%, стоп 10%, трейл 25%',cond,stop=.10,trail=.25,hold=168,entry='dip')
