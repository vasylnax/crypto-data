"""Дії біржі (зміна інтервалу фандингу) і нові лістинги: гіпотези F1–F3, N1–N3."""
import sys, glob, os; sys.path.insert(0,'research')
import bth_lib as L, numpy as np, pandas as pd
def sim(df,idx,side,stop=0.08,tp=0.12,hold=72,cool=24):
    c=df.c.values;h=df.h.values;l=df.l.values;fr=df.fr.values;t=df.index.values;n=len(c);out=[];free=-1;sg=-1 if side=='S' else 1
    for i in idx:
        if i<=free or i+hold+1>=n: continue
        e=c[i];pnl=None
        for j in range(i+1,i+hold+1):
            up=h[j]/e-1;dn=l[j]/e-1
            if side=='S':
                if up>=stop: pnl=-stop;break
                if dn<=-tp: pnl=tp;break
            else:
                if dn<=-stop: pnl=-stop;break
                if up>=tp: pnl=tp;break
        if pnl is None: pnl=(c[j]/e-1)*sg
        out.append((t[i],pnl-sg*fr[i+1:j+1].sum()*(-1)-0.001 if False else pnl+(fr[i+1:j+1].sum() if side=='S' else -fr[i+1:j+1].sum())-0.001,t[i]));free=j+cool
    return out
D={};T0=None
for fn in sorted(glob.glob(os.environ.get('BTH','/tmp/bth_local')+'/*.npz')):
    sym=os.path.basename(fn)[:-4]
    if sym in ('BTCUSDT','ETHUSDT','USDCUSDT','BTCDOMUSDT'): continue
    try: df=L.load(fn)
    except Exception: continue
    nz=np.flatnonzero((df.qv.values>0)&np.isfinite(df.c.values))
    if len(nz)<24*12: continue
    df=df.iloc[:nz[-1]+1]; D[sym]=df; T0=df.index[0] if T0 is None else min(T0,df.index[0])
res={k:[] for k in ('база: шорт будь-коли','F1 став щогодинний → шорт','F1L став щогодинний → лонг','F2 з 1 год назад на 4+ → шорт','F3 з 8 год на 4 год → шорт','N1 новий, +24 год → шорт','N2 новий, +72 год → шорт','N3 новий, +7 днів → шорт','(довідково) N1 → лонг')}
cnt={'f1':0,'new':0}
for sym,df in D.items():
    fr=df.fr.values; pay=np.flatnonzero(fr!=0); n=len(df)
    res['база: шорт будь-коли']+=sim(df,np.arange(200,n,97),'S')
    if len(pay)>6:
        gap=np.diff(pay); 
        # перша виплата з інтервалом 1 після інтервалу >=4
        f1=[pay[k+1] for k in range(1,len(gap)) if gap[k]==1 and gap[k-1]>=4]
        f2=[pay[k+1] for k in range(1,len(gap)) if gap[k]>=4 and gap[k-1]==1]
        f3=[pay[k+1] for k in range(2,len(gap)) if gap[k]==4 and gap[k-1]==8 and gap[k-2]==8]
        cnt['f1']+=len(f1)
        res['F1 став щогодинний → шорт']+=sim(df,f1,'S'); res['F1L став щогодинний → лонг']+=sim(df,f1,'L'); res['F2 з 1 год назад на 4+ → шорт']+=sim(df,f2,'S'); res['F3 з 8 год на 4 год → шорт']+=sim(df,f3,'S')
    if df.index[0]>T0+72:
        cnt['new']+=1
        res['N1 новий, +24 год → шорт']+=sim(df,[24],'S'); res['N2 новий, +72 год → шорт']+=sim(df,[72],'S'); res['N3 новий, +7 днів → шорт']+=sim(df,[168],'S'); res['(довідково) N1 → лонг']+=sim(df,[24],'L')
allt=np.concatenate([df.index.values[::50] for df in D.values()]); mid=int(np.median(allt))
print('монет',len(D),'| переходів на щогодинний фандинг',cnt['f1'],'| нових лістингів',cnt['new'])
for k,v in res.items():
    if len(v)<20: print('%-36s мало подій (%d)'%(k,len(v))); continue
    t=np.array([x[0] for x in v]);p=np.array([x[1] for x in v])
    m=mid if not k.startswith(('N','(')) else int(np.median(t)); a=p[t<m];b=p[t>=m]
    print('%-36s n=%4d серед. %+.2f%% | плюсових %2.0f%% | 1п %+.2f%% (n=%d) | 2п %+.2f%% (n=%d)'%(k,len(p),p.mean()*100,(p>0).mean()*100,a.mean()*100,len(a),b.mean()*100,len(b)))
