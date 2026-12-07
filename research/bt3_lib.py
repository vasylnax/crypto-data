"""Широкий тест: ознаки й симуляція угод на data/bt3 (усі USDT-ф'ючерси Binance, до 3 років)."""
import json, glob, os, gzip, pickle
import numpy as np, pandas as pd
D='data/bt3'; CUT=(pd.Timestamp('2025-11-22')-pd.Timestamp('1970-01-01')).days
def load(sym):
    d=json.load(gzip.open(f'{D}/{sym}.json.gz','rt'))
    df=pd.DataFrame(d['fk'],columns=['day','o','h','l','c','qv','fnet']).set_index('day')
    df=df[~df.index.duplicated()].sort_index()
    met=pd.DataFrame(d['met'],columns=['day','oi','oiv','topacc','toppos','crowd','taker']).set_index('day')
    df=df.join(met[~met.index.duplicated()],how='left')
    f=pd.DataFrame(d['fund'] or [[0,0,0]],columns=['day','fsum','fn']).set_index('day'); df=df.join(f,how='left')
    df['fsum']=df.fsum.fillna(0); df['fn']=df.fn.fillna(0)
    if d['spot']:
        s=pd.DataFrame(d['spot'],columns=['day','sc','sqv','snet']).set_index('day'); df=df.join(s[~s.index.duplicated()],how='left')
    else:
        df['sc']=np.nan; df['sqv']=np.nan; df['snet']=np.nan
    return df
def build():
    btc=load('BTCUSDT'); bc=btc.c
    B=pd.DataFrame({'btc':bc,'btc_ma50':(bc>bc.rolling(50).mean()).astype(float),'btc_ret30':bc/bc.shift(30)-1})
    rows=[]; P={}
    for fn in sorted(glob.glob(f'{D}/*USDT.json.gz')):
        sym=os.path.basename(fn)[:-8]
        if sym in ('BTCUSDT','USDCUSDT','BTCDOMUSDT','DEFIUSDT','FDUSDUSDT','BUSDUSDT','TUSDUSDT'): continue
        try: df=load(sym)
        except Exception: continue
        if len(df)<120 or df.c.min()<=0: continue
        df=df.join(B,how='left'); c=df.c; h=df.h; l=df.l
        r=lambda s,n: s/s.shift(n)-1
        F=pd.DataFrame(index=df.index); F['sym']=sym
        F['ret30']=r(c,30); F['ret7']=r(c,7); F['ret3']=r(c,3)
        F['from_lo90']=c/l.rolling(90,min_periods=30).min()-1
        F['from_hi90']=c/h.rolling(90,min_periods=30).max()-1
        hA=h.rolling(15).max(); F['lower_highs']=((hA<hA.shift(15))&(hA.shift(15)<hA.shift(30))).astype(float)
        F['reclaim20']=(c>h.shift(1).rolling(20).max()).astype(float)
        F['crowd']=df.crowd; F['toppos']=df.toppos; F['d_toppos7']=df.toppos-df.toppos.shift(7); F['d_crowd7']=df.crowd-df.crowd.shift(7)
        F['d_oi7']=df.oi/df.oi.shift(7)-1
        per=df.fsum/df.fn.replace(0,np.nan)
        F['fund7']=per.rolling(7,min_periods=3).mean()*100
        F['fday7']=df.fsum.rolling(7,min_periods=3).mean()*100      # % за добу
        F['snet30']=df.snet.rolling(30,min_periods=20).sum()/df.sqv.rolling(30,min_periods=20).sum()
        F['snet7']=df.snet.rolling(7,min_periods=5).sum()/df.sqv.rolling(7,min_periods=5).sum()
        F['fnet30']=df.fnet.rolling(30,min_periods=20).sum()/df.qv.rolling(30,min_periods=20).sum()
        F['qv30']=df.qv.rolling(30,min_periods=10).mean()
        F['btc_ma50']=df.btc_ma50; F['btc_ret30']=df.btc_ret30
        F['fret30']=(c.shift(-30)/c-1).clip(-1,3)
        F['age']=np.arange(len(df))
        F=F[(F.age>=45)&F.fret30.notna()&F.btc_ma50.notna()]
        rows.append(F); P[sym]=df[['o','h','l','c','fsum']]
    X=pd.concat(rows)
    X['xr']=X.fret30-X.groupby(level=0).fret30.transform('median')
    X['old']=(X.index<CUT)
    pickle.dump((X,P),open('research/bt3.pkl','wb'))
    return X,P
def sim(X,P,mask,side,stop=0.15,tp=0.20,hold=30):
    out=[]
    for sym,g in X[mask].groupby('sym'):
        s=P[sym]; idx=s.index.values; pos={d:i for i,d in enumerate(idx)}; free=-1
        cv=s.c.values; hv=s.h.values; lv=s.l.values; fv=s.fsum.values
        up=g.btc_ma50.to_dict()
        for day in g.index.values:
            i=pos.get(day)
            if i is None or i<=free or i+1>=len(idx): continue
            e=cv[i]; pnl=None; fund=0.0; j=i
            for j in range(i+1,min(i+hold,len(idx)-1)+1):
                hh=hv[j]/e-1; ll=lv[j]/e-1; fund+=fv[j]
                if side=='S':
                    if hh>=stop: pnl=-stop; break
                    if ll<=-tp: pnl=tp; break
                else:
                    if ll<=-stop: pnl=-stop; break
                    if hh>=tp: pnl=tp; break
            if pnl is None: pnl=(cv[j]/e-1)*(-1 if side=='S' else 1)
            fp=fund if side=='S' else -fund
            out.append((sym,day,pnl,fp,pnl+fp-0.001,up.get(day)))
            free=j
    return pd.DataFrame(out,columns=['sym','day','pnl','fund','net','up'])
def rep(X,P,name,mask,side,**k):
    t=sim(X,P,mask,side,**k)
    if len(t)<40: print(f'{name:44s} угод={len(t)} мало'); return None
    t['m']=t.day//30; mm=t.groupby('m').net.mean(); mc=t.groupby('m').size(); mm=mm[mc>=5]
    a=X[mask]; xm=a.groupby(a.index//30).xr.median(); xc=a.groupby(a.index//30).size(); xm=xm[xc>=30]
    o=t[t.day<CUT]; n=t[t.day>=CUT]
    f=lambda z: f'{z.net.mean()*100:+5.1f}%/{(z.net>0).mean():.2f}({len(z)})' if len(z)>=20 else '   —   '
    print(f'{name:44s} угод={len(t):5d} сер={t.net.mean()*100:+5.1f}% (ціна {t.pnl.mean()*100:+5.1f} фанд {t.fund.mean()*100:+5.1f}) міс+ {int((mm>0).sum()):2d}/{len(mm):2d} | старий {f(o)} новий {f(n)} | до ринку {a.xr.median()*100:+5.1f}% міс {int((xm<0).sum())}/{len(xm)} нижче')
    return t
