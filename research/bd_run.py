"""Глибина стакана: гіпотези D1–D6 (research/HYPOTHESES.md). Пороги — з першої половини періоду."""
import sys, glob, os; sys.path.insert(0,'research')
import bth_lib as L, numpy as np, pandas as pd
def sim(df,mask,side,stop=0.08,tp=0.12,hold=72,cool=24,lim=0.0,limwait=6):
    idx=np.flatnonzero(mask.values); c=df.c.values; h=df.h.values; l=df.l.values; fr=df.fr.values; t=df.index.values; n=len(c); out=[]; free=-1; sg=-1 if side=='S' else 1
    for i in idx:
        if i<=free or i+hold+limwait>=n: continue
        e=c[i]; s0=i
        if lim>0:
            e=c[i]*(1+lim); s0=None
            for j in range(i+1,i+limwait+1):
                if h[j]>=e: s0=j; break
            if s0 is None:
                free=i+limwait-1 if os.environ.get('HONEST','1')=='1' else free      # чесна модель: одна лімітка, потім нова спроба
                continue
        pnl=None; j=s0
        for j in range(s0+1,s0+hold+1):
            up=h[j]/e-1; dn=l[j]/e-1
            if side=='S':
                if up>=stop: pnl=-stop; break
                if dn<=-tp: pnl=tp; break
            else:
                if dn<=-stop: pnl=-stop; break
                if up>=tp: pnl=tp; break
        if pnl is None: pnl=(c[j]/e-1)*sg
        fund=fr[s0+1:j+1].sum()
        out.append((t[i],pnl+(fund if side=='S' else -fund)-0.001)); free=j+cool
    return out
DATA={}
for fn in sorted(glob.glob('/tmp/bd_local/*.npz')):
    sym=os.path.basename(fn)[:-4]
    if sym in ('BTCUSDT','ETHUSDT','USDCUSDT','BTCDOMUSDT') or not os.path.exists(f'/tmp/bth_local/{sym}.npz'): continue
    try: df=L.load(f'/tmp/bth_local/{sym}.npz')
    except Exception: continue
    if len(df)<24*40: continue
    b=np.load(fn); B=pd.DataFrame(b['d'].astype(float),index=b['t'],columns=['b5','b4','b3','b2','b1','b02','a02','a1','a2','a3','a4','a5'])
    B=B[~B.index.duplicated()]
    F=L.feats(df).join(B,how='left')
    if F.b2.notna().sum()<24*30: continue
    F['imb2']=F.a2/F.b2; F['imb1']=F.a1/F.b1; F['imb5']=F.a5/F.b5
    F['a5v']=F.a5/F.qv24; F['b5v']=F.b5/F.qv24
    F['db6']=F.b2/F.b2.shift(6)-1; F['da6']=F.a2/F.a2.shift(6)-1; F['r6']=df.c/df.c.shift(6)-1
    fmax=df.h[::-1].rolling(72,min_periods=72).max()[::-1].shift(-1); F['up72']=fmax/df.c-1
    F['fwd24']=df.c.shift(-24)/df.c-1
    DATA[sym]=(df,F)
print('монет із глибиною:',len(DATA))
allF=pd.concat([F[(F.qv24>3e6)&F.b2.notna()][['imb2','imb1','imb5','a5v','b5v','db6','da6','r6','r24','up72','fwd24','from_lo90']].iloc[::4].assign(t=F[(F.qv24>3e6)&F.b2.notna()].index[::4]) for df,F in DATA.values()])
mid=int(allF.t.median()); A1=allF[allF.t<mid]
q=lambda c,p: float(A1[c].quantile(p))
print('рядків',len(allF),'| середина',pd.Timestamp('1970-01-01')+pd.Timedelta(hours=mid),'| imb2 медіана %.2f, квартилі %.2f / %.2f | a5v квартиль %.3f'%(q('imb2',.5),q('imb2',.25),q('imb2',.75),q('a5v',.25)))
def run(name,cond,side,**kw):
    out=[]
    for sym,(df,F) in DATA.items():
        m=(cond(F)&(F.qv24>3e6)&F.b2.notna()).fillna(False)
        if m.any(): out+=sim(df,m,side,**kw)
    if len(out)<60: print(f'{name:58s} угод={len(out)} мало'); return
    t=pd.DataFrame(out,columns=['t','net']); o=t[t.t<mid]; w=t[t.t>=mid]; t['m']=t.t//720; mm=t.groupby('m').net.mean(); mc=t.groupby('m').size(); mm=mm[mc>=5]
    f=lambda z: f'{z.net.mean()*100:+5.2f}/{(z.net>0).mean():.2f}({len(z)})' if len(z)>=20 else '   —   '
    print(f'{name:58s} угод={len(t):6d} сер={t.net.mean()*100:+5.2f}% | 1п {f(o)} 2п {f(w)} | міс+ {int((mm>0).sum())}/{len(mm)}')
ANY=lambda F: F.b2.notna()
print('\n=== база (монети з даними глибини) ==='); run('шорт будь-коли',ANY,'S'); run('лонг будь-коли',ANY,'L'); run('шорт будь-коли, лімітка +2%',ANY,'S',lim=0.02)
print('\n=== D1 перекіс у межах 2% ===')
run('шорт: продавців більше (ask2 > 1.5 bid2)',lambda F:F.imb2>1.5,'S'); run('шорт: покупців більше (ask2 < bid2/1.5)',lambda F:F.imb2<1/1.5,'S')
run('лонг: покупців більше (ask2 < bid2/1.5)',lambda F:F.imb2<1/1.5,'L'); run('лонг: продавців більше (ask2 > 1.5 bid2)',lambda F:F.imb2>1.5,'L')
run('шорт: перекіс у 5% (ask5 > 1.5 bid5)',lambda F:F.imb5>1.5,'S'); run('шорт: (ask5 < bid5/1.5)',lambda F:F.imb5<1/1.5,'S')
print('\n=== D2 тонкий стакан над ціною у монети, що росте (+10% за добу) ===')
a25=q('a5v',.25); a75=q('a5v',.75)
run('шорт: росте, зверху тонко',lambda F:(F.r24>=0.10)&(F.a5v<a25),'S'); run('шорт: росте, зверху товсто',lambda F:(F.r24>=0.10)&(F.a5v>a75),'S')
run('лонг: росте, зверху тонко',lambda F:(F.r24>=0.10)&(F.a5v<a25),'L'); run('лонг: росте, зверху товсто',lambda F:(F.r24>=0.10)&(F.a5v>a75),'L')
print('\n=== D3 / D4 глибина зникла на 30% за 6 год при тихій ціні (±3%) ===')
run('шорт: зникли покупці (bid2 -30%)',lambda F:(F.db6<=-0.3)&(F.r6.abs()<0.03),'S'); run('лонг: зникли покупці (bid2 -30%)',lambda F:(F.db6<=-0.3)&(F.r6.abs()<0.03),'L')
run('лонг: зникли продавці (ask2 -30%)',lambda F:(F.da6<=-0.3)&(F.r6.abs()<0.03),'L'); run('шорт: зникли продавці (ask2 -30%)',lambda F:(F.da6<=-0.3)&(F.r6.abs()<0.03),'S')
print('\n=== D5 шорт-сетапи з ліміткою +2%: фільтр за стаканом ===')
S={'S8':lambda F:(F.fmin72<-0.03)&(F.f>=0)&(F.r168>=0.30),'S1b':lambda F:(F.f<=-0.05)&(F.oi24>=0.15)&(F.r24>=0),'S5':lambda F:(F.r24>=0.20)&(F.oi6<=-0.10)}
for sn,fm in S.items():
    run(f'{sn} усі',fm,'S',lim=0.02); run(f'{sn} & ask2 >= bid2',lambda F,fm=fm:fm(F)&(F.imb2>=1),'S',lim=0.02); run(f'{sn} & ask2 < bid2',lambda F,fm=fm:fm(F)&(F.imb2<1),'S',lim=0.02)
allS=lambda F: S['S8'](F)|S['S1b'](F)|S['S5'](F)
run('три сетапи разом',allS,'S',lim=0.02); run('три сетапи & ask2 >= bid2',lambda F:allS(F)&(F.imb2>=1),'S',lim=0.02); run('три сетапи & ask2 < bid2',lambda F:allS(F)&(F.imb2<1),'S',lim=0.02)
run('три сетапи & зверху тонко (a5v нижня чверть)',lambda F:allS(F)&(F.a5v<a25),'S',lim=0.02); run('три сетапи & зверху товсто (верхня чверть)',lambda F:allS(F)&(F.a5v>a75),'S',lim=0.02)
print('\n=== D6 перед ракетами (+100% за 72 год, за попередню добу < +20%) ===')
R=allF[(allF.r24<0.2)&allF.up72.notna()]; y=R.up72>=1.0; base=y.mean(); print('звичайна година: %.2f%%'%(base*100))
for name,m in (('зверху тонко (a5v нижня чверть)',R.a5v<a25),('зверху товсто (верхня чверть)',R.a5v>a75),('знизу тонко (b5v нижня чверть)',R.b5v<q('b5v',.25)),('знизу товсто',R.b5v>q('b5v',.75)),
               ('продавців більше (imb2>1.5)',R.imb2>1.5),('покупців більше (imb2<0.67)',R.imb2<0.67),('продавці зникли за 6 год (-30%)',R.da6<=-0.3),('покупці зникли за 6 год (-30%)',R.db6<=-0.3)):
    m=m.fillna(False); print(f'  {name:36s} випадків={int(m.sum()):6d} ракета: {y[m].mean()*100:5.2f}% (у {y[m].mean()/base:4.1f} раза) | покриває {(y&m).sum()/y.sum()*100:4.1f}% ракет')
print('\nкореляція рангів із рухом за 24 год (1п / 2п):')
for c in ('imb1','imb2','imb5','a5v','b5v','db6','da6'):
    print(f'  {c:5s} {allF[allF.t<mid][[c,"fwd24"]].corr(method="spearman").iloc[0,1]:+.3f} {allF[allF.t>=mid][[c,"fwd24"]].corr(method="spearman").iloc[0,1]:+.3f}')
