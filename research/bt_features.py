import json, glob, os
import numpy as np, pandas as pd
D='data/bt'

def load(sym):
    d=json.load(open(f'{D}/{sym}.json'))
    sp=pd.DataFrame(d['spot'],columns=['day','o','h','l','c','qv','net','n']).set_index('day')
    met=pd.DataFrame(d['met'],columns=['day','oi','oiv','topacc','toppos','crowd','taker']).set_index('day').sort_index()
    df=sp.join(met,how='left')
    if d['fund']:
        f=pd.DataFrame(d['fund'],columns=['ts','fr']); f['day']=f.ts//86400; df=df.join(f.groupby('day').fr.mean(),how='left')
    else: df['fr']=np.nan
    if d['fk']:
        k=pd.DataFrame(d['fk'],columns=['day','fc','fqv']).set_index('day'); df=df.join(k[['fqv']],how='left')
    else: df['fqv']=np.nan
    return df

btc=load('BTCUSDT')
rows=[]
for fn in sorted(glob.glob(f'{D}/*USDT.json')):
    sym=os.path.basename(fn)[:-5]
    if sym=='BTCUSDT': continue
    df=load(sym)
    df=df.join(btc[['c']].rename(columns={'c':'btc'}),how='left')
    if df.oi.notna().sum()<60: continue
    c=df.c; h=df.h; l=df.l
    r=lambda s,n: s/s.shift(n)-1
    F=pd.DataFrame(index=df.index)
    F['sym']=sym
    F['net30_vol']=df.net.rolling(30).sum()/df.qv.rolling(30).sum()
    F['net14_vol']=df.net.rolling(14).sum()/df.qv.rolling(14).sum()
    F['net7_vol']=df.net.rolling(7).sum()/df.qv.rolling(7).sum()
    F['pos14']=(df.net>0).rolling(14).sum()
    F['rs7']=r(c,7)-r(df.btc,7); F['rs14']=r(c,14)-r(df.btc,14); F['rs30']=r(c,30)-r(df.btc,30)
    F['ret30']=r(c,30); F['ret7']=r(c,7)
    F['from_lo90']=c/l.rolling(90,min_periods=30).min()-1
    F['from_hi90']=c/h.rolling(90,min_periods=30).max()-1
    hA=h.rolling(15).max(); hB=hA.shift(15); hC=hA.shift(30)
    F['lower_highs']=((hA<hB)&(hB<hC)).astype(float)
    F['reclaim20']=(c>h.shift(1).rolling(20).max()).astype(float)
    lA=l.rolling(15).min(); lB=lA.shift(15); lC=lA.shift(30)
    F['higher_lows']=((lA>=lB*0.97)&(lB>=lC*0.97)).astype(float)
    F['crowd']=df.crowd; F['d_crowd7']=df.crowd-df.crowd.shift(7)
    F['toppos']=df.toppos; F['d_toppos7']=df.toppos-df.toppos.shift(7); F['d_toppos2']=df.toppos-df.toppos.shift(2)
    F['topacc']=df.topacc
    F['d_oi7']=df.oi/df.oi.shift(7)-1
    F['oi_spotvol']=df.oiv/df.qv.rolling(7).mean()
    F['fvol_spotvol']=df.fqv.rolling(7).sum()/df.qv.rolling(7).sum()
    F['fund7']=df.fr.rolling(7,min_periods=3).mean()*100
    F['taker7']=df.taker.rolling(7).mean()
    F['btc_ma50']=(df.btc>df.btc.rolling(50).mean()).astype(float)
    F['btc_ret30']=r(df.btc,30)
    # outcomes
    fh=pd.concat([h.shift(-i) for i in range(1,31)],axis=1); fl=pd.concat([l.shift(-i) for i in range(1,31)],axis=1)
    F['fmax30']=fh.max(axis=1)/c-1; F['fmin30']=fl.min(axis=1)/c-1
    F['fmax14']=fh.iloc[:,:14].max(axis=1)/c-1
    F['fret30']=c.shift(-30)/c-1
    # path: +20% before -15%
    up=fh.values/c.values[:,None]-1; dn=fl.values/c.values[:,None]-1
    win=[]
    for i in range(len(c)):
        res=np.nan
        if not np.isnan(up[i]).any():
            res=0.0
            for j in range(30):
                if dn[i,j]<=-0.15: res=0.0; break
                if up[i,j]>=0.20: res=1.0; break
        win.append(res)
    F['win']=win
    rows.append(F)
X=pd.concat(rows)
X=X[X.toppos.notna()&X.win.notna()&X.net30_vol.notna()]
X.to_pickle('research/bt_X.pkl')
print(X.shape, X.sym.nunique(), 'base win', round(X.win.mean(),3), 'avg fret30', round(X.fret30.mean(),3), 'med', round(X.fret30.median(),3))
print('date range', pd.to_datetime(X.index.min(),unit='D'), pd.to_datetime(X.index.max(),unit='D'))
