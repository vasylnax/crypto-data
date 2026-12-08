"""Суцільна перевірка ознак на угодах бота за три роки. Зберігає таблицю угод у /tmp/trades3y.pkl."""
import sys, glob, os; sys.path.insert(0,'research')
import bth_lib as L, numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
LIM=float(os.environ.get('LIM','0.02')); WAIT=int(os.environ.get('WAIT','6')); COOL=int(os.environ.get('COOL','24'))
def sim(df,mask,stop=0.08,tp=0.12,hold=72):
    idx=np.flatnonzero(mask); c=df.c.values;h=df.h.values;l=df.l.values;fr=df.fr.values;n=len(c);out=[];free=-1
    for i in idx:
        if i<=free or i+72+WAIT>=n: continue
        e=c[i]*(1+LIM); s0=None
        if LIM==0: s0=i
        else:
            for j in range(i+1,i+WAIT+1):
                if h[j]>=e: s0=j;break
        if s0 is None: free=i+WAIT-1; continue      # чесна модель: одна лімітка, потім нова спроба
        pnl=None
        for j in range(s0+1,s0+hold+1):
            if h[j]/e-1>=stop: pnl=-stop;break
            if l[j]/e-1<=-tp: pnl=tp;break
        if pnl is None: pnl=1-c[j]/e
        out.append((i,s0,j,pnl+fr[s0+1:j+1].sum()-0.001,(l[i+1:s0+1].min()/c[i]-1) if s0>i else 0.0,bool(mask[max(i,s0-1)]))); free=j+COOL
    return out
def masks(F):
    s8=((F.fmin72<-0.03)&(F.f>=0)&(F.r168>=0.30)); s1=((F.f<=-0.05)&(F.oi24>=0.15)&(F.r24>=0)); s5=((F.r24>=0.20)&(F.oi6<=-0.10))
    ok=(F.f>=-0.15)&(F.qv24>3e6)
    return [(x&ok).fillna(False).values for x in (s8,s1,s5)]
SKIP=('BTCUSDT','ETHUSDT','USDCUSDT','BTCDOMUSDT')
main0=int(L.load('/tmp/bth_local/BTCUSDT.npz').index[0])
rows=[]
for yi,(d,name) in enumerate((('/tmp/bth_y3','2023-24'),('/tmp/bth_y2','2024-25'),('/tmp/bth_local','2025-26'))):
    files=[f for f in sorted(glob.glob(d+'/*.npz')) if os.path.basename(f)[:-4] not in SKIP]
    btc=L.load(d+'/BTCUSDT.npz'); t0=int(btc.index[0]); T=int(btc.index[-1])-t0+1
    up=np.zeros(T); cnt=np.zeros(T); sr=np.zeros(T); nsig=np.zeros(T)
    for fn in files:                                   # прохід 1: ширина ринку і кількість сигналів по годинах
        try: df=L.load(fn)
        except Exception: continue
        if len(df)<24*40: continue
        F=L.feats(df); k=(df.index.values-t0).astype(int); ok=(k>=0)&(k<T)&np.isfinite(F.r24.values)&(F.qv24.values>3e6)
        np.add.at(up,k[ok],(F.r24.values[ok]>0)); np.add.at(cnt,k[ok],1); np.add.at(sr,k[ok],np.clip(F.r24.values[ok],-.5,.5))
        m=np.logical_or.reduce(masks(F)); ok2=(k>=0)&(k<T)&m; np.add.at(nsig,k[ok2],1)
    breadth=np.where(cnt>20,up/np.maximum(cnt,1),np.nan); mkt=np.where(cnt>20,sr/np.maximum(cnt,1),np.nan)
    nsig24=pd.Series(nsig).rolling(24,min_periods=1).sum().values
    bF=pd.DataFrame({'btc24':btc.c/btc.c.shift(24)-1,'btc168':btc.c/btc.c.shift(168)-1,'btc720':btc.c/btc.c.shift(720)-1})
    for fn in files:                                   # прохід 2: угоди й ознаки
        sym=os.path.basename(fn)[:-4]
        try: df=L.load(fn)
        except Exception: continue
        if len(df)<24*40: continue
        F=L.feats(df); M=masks(F); m=np.logical_or.reduce(M)
        if not m.any(): continue
        c=df.c
        F['oi72']=df.oi/df.oi.shift(72)-1; F['oiusd']=df.oi*c; F['oi_turn']=F.oiusd/F.qv24
        F['hi72']=c/df.h.rolling(72).max()-1; F['hi168']=c/df.h.rolling(168).max()-1; F['wick']=(df.h-c)/c; F['range1']=(df.h-df.l)/c
        F['sigma']=np.log(c).diff().rolling(168,min_periods=100).std()*np.sqrt(24)
        F['basis']=c/df.sc-1; F['hasspot']=df.sc.notna().astype(float); F['topacc']=df.topacc
        F['spot_share']=df.sqv.rolling(24,min_periods=18).sum()/F.qv24
        F['r6']=c/c.shift(6)-1; F['up_streak']=(c>c.shift(1)).rolling(6).sum()
        F['f_chg24']=F.f-(df.flast*100).shift(24)
        fmax=df.h[::-1].rolling(72,min_periods=72).max()[::-1].shift(-1); y=((fmax/c-1>=1.0)&(F.r24.fillna(0)<0.2)).values; t=df.index.values
        st=[];last=-10**9
        for i in np.flatnonzero(y):
            if t[i]-last>168: st.append(t[i])
            last=t[i]
        sa=np.array(st)+72
        pay=np.flatnonzero(df.fr.values!=0); gap=np.full(len(df),np.nan)
        if len(pay)>2:
            g=np.r_[np.nan,np.diff(pay)]; ix=np.searchsorted(pay,np.arange(len(df)),side='right')-1; gap=np.where(ix>=0,g[np.clip(ix,0,None)],np.nan)
        new=df.index[0]>t0+72; prev=None
        for (i,s0,j,p,dip,still) in sim(df,m):
            ts=int(t[i]); k=ts-t0
            if yi==1 and ts>=main0: continue           # перекриття з основним роком
            r={'y':name,'yi':yi,'sym':sym,'t':ts,'p':p,'S8':bool(M[0][i]),'S1b':bool(M[1][i]),'S5':bool(M[2][i]),'ntag':int(M[0][i])+int(M[1][i])+int(M[2][i]),
               'delay':s0-i,'dip':dip,'still':still,'hold':j-s0,'hour':ts%24,'dow':(ts//24+3)%7,'fundhour':float(df.fr.values[i]!=0),
               'serial':float(len(sa)>0 and bool(((sa<ts-96)&(sa>=ts-2160)).any())),'age':(ts-int(df.index[0]))/24 if new else np.nan,'fint':gap[i],
               'breadth':breadth[k] if 0<=k<T else np.nan,'mkt24':mkt[k] if 0<=k<T else np.nan,'nsig_h':nsig[k] if 0<=k<T else np.nan,'nsig24':nsig24[k] if 0<=k<T else np.nan,
               'btc24':bF.btc24.get(ts,np.nan),'btc168':bF.btc168.get(ts,np.nan),'btc720':bF.btc720.get(ts,np.nan),
               'prev_p':prev[0] if prev else np.nan,'prev_gap':(ts-prev[1]) if prev else np.nan}
            for col in ('f','fmin72','f_chg24','r1','r4','r6','r24','r72','r168','oi4','oi6','oi24','oi72','oiusd','oi_turn','crowd','toppos','topacc','dcrowd24','dtop24','snet24','fnet24','vrel',
                        'from_lo90','qv24','hi72','hi168','wick','range1','sigma','basis','hasspot','spot_share','up_streak'):
                r[col]=F[col].values[i]
            rows.append(r); prev=(p,ts)
    print(name,'угод',sum(1 for r in rows if r['y']==name),flush=True)
R=pd.DataFrame(rows); R['rel']=R.r24-R.mkt24
R['half']=0
for yi in range(3):
    m=R.yi==yi; R.loc[m,'half']=2*yi+(R.t[m]>=R.t[m].median()).astype(int)
R.to_pickle(os.environ.get('OUTPKL','/tmp/trades3y.pkl')); print('разом',len(R),'серед. %+.2f%%'%(R.p.mean()*100),'по роках',(R.groupby('y').p.mean()*100).round(2).to_dict())
