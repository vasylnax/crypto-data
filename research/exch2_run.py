"""Чи гірші шорт-сетапи бота у вікні після переходу монети на щогодинний фандинг (і коли фандинг уже щогодинний)."""
import sys, glob, os; sys.path.insert(0,'research')
import bth_lib as L, numpy as np, pandas as pd
exec(open('research/exit_run.py').read().split("DATA={}")[0].split("import bth_lib as L, numpy as np, pandas as pd")[1])
rows=[]
for fn in sorted(glob.glob(os.environ.get('BTH','/tmp/bth_local')+'/*.npz')):
    sym=os.path.basename(fn)[:-4]
    if sym in ('BTCUSDT','ETHUSDT','USDCUSDT','BTCDOMUSDT'): continue
    try: df=L.load(fn)
    except Exception: continue
    if len(df)<24*40: continue
    F=L.feats(df)
    m=((((F.fmin72<-0.03)&(F.f>=0)&(F.r168>=0.30))|((F.f<=-0.05)&(F.oi24>=0.15)&(F.r24>=0))|((F.r24>=0.20)&(F.oi6<=-0.10)))&(F.f>=-0.15)&(F.qv24>3e6)).fillna(False).values
    if not m.any(): continue
    fr=df.fr.values; pay=np.flatnonzero(fr!=0); n=len(df); since=np.full(n,10**6); hourly=np.zeros(n,bool); gapnow=np.full(n,8)
    if len(pay)>3:
        gap=np.diff(pay)
        for k in range(1,len(gap)):
            if gap[k]==1 and gap[k-1]>=4: 
                a=pay[k+1]; since[a:a+400]=np.minimum(since[a:a+400],np.arange(min(400,n-a)))
        g=np.r_[8,gap]; idx=np.searchsorted(pay,np.arange(n),side='right')-1; gapnow=np.where(idx>=0,g[np.clip(idx,0,None)],8)
    t=df.index.values; pos={x:i for i,x in enumerate(t)}
    for ts,p,d in sim(df,m,{}):
        i=pos[ts]; rows.append((ts,p,since[i],gapnow[i]))
R=pd.DataFrame(rows,columns=['t','p','since','gap']); mid=R.t.median()
def show(name,m):
    x=R[m]; a=x[x.t<mid]; b=x[x.t>=mid]
    print('%-52s n=%4d серед. %+.2f%% | плюсових %2.0f%% | 1п %+.2f%% (n=%d) | 2п %+.2f%% (n=%d)'%(name,len(x),x.p.mean()*100,(x.p>0).mean()*100,a.p.mean()*100 if len(a) else 0,len(a),b.p.mean()*100 if len(b) else 0,len(b)))
show('усі сигнали бота',R.p>-9)
show('до 24 год після переходу на щогодинний',R.since<24); show('до 72 год після переходу',R.since<72); show('72–240 год після переходу',(R.since>=72)&(R.since<240)); show('не було переходу (або давно)',R.since>=240)
show('фандинг зараз щогодинний',R.gap==1); show('фандинг зараз раз на 4 год',R.gap==4); show('фандинг зараз раз на 8 год',R.gap>=8)
