"""Шорти бота за режимом біткоїна (вище/нижче середньої 50 днів; рух BTC за 30 днів). Після перегляду, не гіпотеза."""
import sys, glob, os; sys.path.insert(0,'research')
import bth_lib as L, numpy as np, pandas as pd
exec(open('research/exit_run.py').read().split("DATA={}")[0].split("import bth_lib as L, numpy as np, pandas as pd")[1])
rows=[]
for d,name in (('/tmp/bth_y3','2023-24'),('/tmp/bth_y2','2024-25'),('/tmp/bth_local','2025-26')):
    b=L.load(d+'/BTCUSDT.npz'); ma=b.c.rolling(1200).mean(); up=(b.c>ma); r30=b.c/b.c.shift(720)-1
    for fn in sorted(glob.glob(d+'/*.npz')):
        sym=os.path.basename(fn)[:-4]
        if sym in ('BTCUSDT','ETHUSDT','USDCUSDT','BTCDOMUSDT'): continue
        try: df=L.load(fn)
        except Exception: continue
        if len(df)<24*40: continue
        F=L.feats(df)
        m=((((F.fmin72<-0.03)&(F.f>=0)&(F.r168>=0.30))|((F.f<=-0.05)&(F.oi24>=0.15)&(F.r24>=0))|((F.r24>=0.20)&(F.oi6<=-0.10)))&(F.f>=-0.15)&(F.qv24>3e6)).fillna(False).values
        if not m.any(): continue
        for ts,p,h in sim(df,m,{}):
            if ts in ma.index and np.isfinite(ma.get(ts,np.nan)): rows.append((name,ts,p,bool(up.get(ts)),r30.get(ts,np.nan)))
R=pd.DataFrame(rows,columns=['y','t','p','up','r30'])
def line(nm,x): return '%-34s n=%4d серед. %+.2f%% плюсових %2.0f%%'%(nm,len(x),x.p.mean()*100,(x.p>0).mean()*100) if len(x)>20 else '%-34s мало (%d)'%(nm,len(x))
for y in ('2023-24','2024-25','2025-26','усі'):
    X=R if y=='усі' else R[R.y==y]; print(y, '| частка часу, коли сигнали при BTC вище середньої: %.0f%%'%(X.up.mean()*100))
    print('  ',line('BTC вище середньої 50 днів',X[X.up])); print('  ',line('BTC нижче середньої',X[~X.up]))
    print('  ',line('BTC за 30 днів > +15%',X[X.r30>0.15])); print('  ',line('BTC за 30 днів від -5% до +15%',X[(X.r30<=0.15)&(X.r30>=-0.05)])); print('  ',line('BTC за 30 днів < -5%',X[X.r30<-0.05]))
