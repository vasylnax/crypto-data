"""Серійні монети: чи схожість на стан перед власною попередньою ракетою підвищує шанс (R6, R7)."""
import sys, glob, os; sys.path.insert(0,'research')
import bth_lib as L, numpy as np, pandas as pd
FE=['oi72','rng72','crowd','f','vol72','r168']; rows=[]
for fn in sorted(glob.glob('/tmp/bth_local/*.npz')):
    sym=os.path.basename(fn)[:-4]
    if sym in ('BTCUSDT','ETHUSDT','USDCUSDT','BTCDOMUSDT'): continue
    try: df=L.load(fn)
    except Exception: continue
    if len(df)<24*10: continue
    F=L.feats(df); c=df.c
    fmax=df.h[::-1].rolling(72,min_periods=72).max()[::-1].shift(-1); F['up72']=fmax/c-1
    F['oi72']=df.oi/df.oi.shift(72)-1; F['rng72']=df.h.rolling(72).max()/df.l.rolling(72).min()-1
    F['vol72']=df.qv.rolling(72).sum()/df.qv.rolling(720,min_periods=360).sum().shift(72)*10
    F['hasspot']=df.sc.notna().astype(float); F['px']=c
    y=((F.up72>=1.0)&(F.r24.fillna(0)<0.2)).values; t=F.index.values
    st=[]; last=-10**9
    for i in np.flatnonzero(y):
        if t[i]-last>168: st.append(i)
        last=t[i]
    if not st: continue
    st=np.array(st); ts=t[st]
    # для кожної години: остання ракета зі стартом у [x-2160, x-168)
    k=np.searchsorted(ts,t-168,side='left')-1; ok=(k>=0)&(ts[np.clip(k,0,None)]>=t-2160)
    j=st[np.clip(k,0,None)]
    G=F[FE+['up72','r24','px','hasspot','qv24']].copy(); G['t']=t; G['sym']=sym
    for f in FE: G['p_'+f]=F[f].values[j]
    G['p_px']=F.px.values[j]; G['since']=(t-t[j])/24
    rows.append(G[ok&(F.qv24>3e6).values].iloc[::4])
X=pd.concat(rows); X=X[X.up72.notna()&(X.r24.fillna(0)<0.2)]; mid=int(X.t.median()); A=X[X.t<mid]
print('серійних годин',len(X),'монет',X.sym.nunique())
D=0; n=0
for f in FE:
    med=A[f].median(); iqr=A[f].quantile(.75)-A[f].quantile(.25)
    z=((X[f]-med)/iqr).clip(-3,3); zp=((X['p_'+f]-med)/iqr).clip(-3,3); d=(z-zp).abs()
    D=D+d.fillna(0); n=n+d.notna()
X['dist']=D/n.clip(lower=1); X=X[n>=4]
q1,q2=A.assign(dist=X.dist).dist.quantile([1/3,2/3]) if False else X[X.t<mid].dist.quantile([1/3,2/3])
y=X.up72>=1.0
def rk(name,m):
    m=m.fillna(False); s=[]
    for half in (X.t<mid,X.t>=mid):
        mm=m&half; s.append('%.2f%% (n=%d, монет %d)'%(y[mm].mean()*100,mm.sum(),X[mm].sym.nunique()))
    print(f'  {name:50s} 1п {s[0]} | 2п {s[1]}')
rk('усі серійні',X.dist>-1)
print('R6 схожість на стан перед попередньою ракетою:'); rk('найсхожіша третина',X.dist<=q1); rk('середня',(X.dist>q1)&(X.dist<=q2)); rk('найменш схожа третина',X.dist>q2)
for f in FE:
    med=A[f].median(); iqr=A[f].quantile(.75)-A[f].quantile(.25); d=((X[f]-X['p_'+f])/iqr).abs()
    rk(f'  лише {f}: близько (<0.5 IQR)',d<0.5); rk(f'  лише {f}: далеко (>1.5 IQR)',d>1.5)
r=X.px/X.p_px
print('R7 ціна відносно старту попередньої ракети:'); rk('нижче стартової більш як на 25%',r<0.75); rk('на стартовому майданчику (±25%)',(r>=0.75)&(r<=1.25)); rk('вище на 25–50%',(r>1.25)&(r<=1.5)); rk('вище 1.5x',(r>1.5)&(r<=3)); rk('вище 3x',r>3)
print('час від попередньої:'); rk('7–21 день',X.since<21); rk('21–45 днів',(X.since>=21)&(X.since<45)); rk('45–90 днів',X.since>=45)
B=(X.oi72>0.3)&(X.rng72>0.4); rk('B (гойдає+OI) серед серійних',B); rk('B і на майданчику ±25%',B&(r>=0.75)&(r<=1.25)); rk('B і вище 1.5x',B&(r>1.5)); rk('B і найсхожіша третина',B&(X.dist<=q1)); rk('B і найменш схожа',B&(X.dist>q2))
