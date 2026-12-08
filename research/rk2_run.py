"""Що ще підвищує шанс ракети: вік лістингу, «серійні» монети, хвилі, час доби (гіпотези R1–R5)."""
import sys, glob, os; sys.path.insert(0,'research')
import bth_lib as L, numpy as np, pandas as pd
rows=[]; T0=None; raw={}
for fn in sorted(glob.glob(os.environ.get('BTH','/tmp/bth_local')+'/*.npz')):
    sym=os.path.basename(fn)[:-4]
    if sym in ('BTCUSDT','ETHUSDT','USDCUSDT','BTCDOMUSDT'): continue
    try: df=L.load(fn)
    except Exception: continue
    if len(df)<24*10: continue
    raw[sym]=df; T0=df.index[0] if T0 is None else min(T0,df.index[0])
starts=[]                                                     # (година, монета) — перші години ракет
for sym,df in raw.items():
    F=L.feats(df); c=df.c
    fmax=df.h[::-1].rolling(72,min_periods=72).max()[::-1].shift(-1); F['up72']=fmax/c-1
    F['oi72']=df.oi/df.oi.shift(72)-1; F['rng72']=df.h.rolling(72).max()/df.l.rolling(72).min()-1
    F['hasspot']=df.sc.notna().astype(float)
    F['from_lo']=c/df.l.rolling(2160,min_periods=24).min()-1
    new=df.index[0]>T0+72; F['age']=(F.index-df.index[0])/24 if new else 9999.0
    y=((F.up72>=1.0)&(F.r24.fillna(0)<0.2)).values; t=F.index.values
    st=[]; last=-10**9
    for i in np.flatnonzero(y):
        if t[i]-last>168: st.append(t[i])
        last=t[i]
    starts+=[(x,sym) for x in st]
    sa=np.array(st)
    F['prev90']=[int(((sa<x-168)&(sa>=x-2160)).any()) if len(sa) else 0 for x in t]
    F['sym']=sym; F['t']=t
    rows.append(F[(F.qv24>3e6)|(F.age<3)][['up72','r24','oi72','rng72','hasspot','from_lo','age','prev90','sym','t','qv24']].iloc[::4])
X=pd.concat(rows); X=X[X.up72.notna()]
S=pd.DataFrame(starts,columns=['t','sym']); print('монет',len(raw),'рядків',len(X),'стартів ракет',len(S),'у монет',S.sym.nunique())
cnt=np.array([((S.t<x-72)&(S.t>=x-240)).sum() for x in np.unique(X.t)]); wave=pd.Series(cnt,index=np.unique(X.t)); X['wave']=X.t.map(wave)
mid=int(X.t.median()); w75=float(X[X.t<mid].wave.quantile(.75)); print('хвиля: стартів за 7 днів, медіана %d, верхня чверть >= %d'%(X.wave.median(),w75))
R=X[X.r24.fillna(0)<0.2]; y=R.up72>=1.0
def rk(name,m):
    m=m.fillna(False); s=[]
    for half in (R.t<mid,R.t>=mid):
        b=y[half].mean(); mm=m&half; s.append('%.2f%% (у %.1f раза, n=%d, покриває %.0f%%)'%(y[mm].mean()*100,y[mm].mean()/b,mm.sum(),100*(y&mm).sum()/max((y&half).sum(),1)))
    print(f'  {name:46s} 1п {s[0]} | 2п {s[1]}')
print('звичайна година: 1п %.2f%% | 2п %.2f%%'%(y[R.t<mid].mean()*100,y[R.t>=mid].mean()*100))
rk('R1 вік < 7 днів',R.age<7); rk('R1 вік < 30 днів',R.age<30); rk('R1 вік < 60 днів',R.age<60); rk('вік 60–180 днів',(R.age>=60)&(R.age<180)); rk('старі (>180 днів або до початку даних)',R.age>=180)
rk('R2 серійна: ракета за попередні 90 днів',R.prev90==1); rk('не було ракети',R.prev90==0)
rk('R3 хвиля (верхня чверть)',R.wave>=w75); rk('штиль (стартів <= нижня чверть)',R.wave<=float(X[X.t<mid].wave.quantile(.25)))
A=(R.hasspot==0)&(R.oi72>0.3)&(R.from_lo>1.0); B=(R.oi72>0.3)&(R.rng72>0.4)
rk('A: без споту + OI+30% + від дна >100%',A); rk('A і серійна',A&(R.prev90==1)); rk('A і вік < 60',A&(R.age<60)); rk('A і хвиля',A&(R.wave>=w75)); rk('A і серійна і хвиля',A&(R.prev90==1)&(R.wave>=w75))
rk('B: гойдає + OI+30%',B); rk('B і серійна',B&(R.prev90==1)); rk('B і хвиля',B&(R.wave>=w75)); rk('B і без споту',B&(R.hasspot==0)); rk('B, без споту, серійна',B&(R.hasspot==0)&(R.prev90==1))
rk('серійна і без споту',(R.prev90==1)&(R.hasspot==0)); rk('серійна, без споту, хвиля',(R.prev90==1)&(R.hasspot==0)&(R.wave>=w75))
print('\nR4 старти за годиною UTC (по 4 год):',np.bincount((S.t.values%24)//4,minlength=6).tolist(),'| за днем тижня (пн..нд):',np.bincount(((S.t.values//24)+3)%7,minlength=7).tolist())
print('місяці:',pd.Series(pd.to_datetime(S.t.values*3600,unit='s').strftime('%y-%m')).value_counts().sort_index().to_dict())
print('найчастіші:',S.sym.value_counts().head(15).to_dict())
