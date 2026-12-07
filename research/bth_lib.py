"""Погодинний тест: ознаки, події S1–S9, симуляція угод (стоп/тейк по годинних хаях/лоях, фандинг, комісія)."""
import glob, os, numpy as np, pandas as pd
def load(path):
    d=np.load(path); t=d['t']; k=d['k'].astype(np.float64); m=d['m'].astype(np.float64); s=d['s'].astype(np.float64)
    df=pd.DataFrame({'o':k[:,0],'h':k[:,1],'l':k[:,2],'c':k[:,3],'qv':k[:,4],'fnet':k[:,5],'oi':m[:,0],'topacc':m[:,1],'toppos':m[:,2],'crowd':m[:,3],
                     'sc':s[:,0],'sqv':s[:,1],'snet':s[:,2]},index=t)
    df=df[~df.index.duplicated()]
    f=d['f']; fr=pd.Series(f[:,1],index=f[:,0].astype(int)) if len(f) else pd.Series(dtype=float)
    fr=fr[~fr.index.duplicated()]
    df['fr']=fr.reindex(df.index).fillna(0.0)                    # фандинг, сплачений у цю годину
    df['flast']=fr.reindex(df.index).ffill()                      # остання відома ставка
    return df
def feats(df):
    c=df.c; F=pd.DataFrame(index=df.index)
    r=lambda n: c/c.shift(n)-1
    F['r1']=r(1); F['r4']=r(4); F['r24']=r(24); F['r72']=r(72); F['r168']=r(168)
    F['oi4']=df.oi/df.oi.shift(4)-1; F['oi6']=df.oi/df.oi.shift(6)-1; F['oi24']=df.oi/df.oi.shift(24)-1
    F['dcrowd24']=df.crowd-df.crowd.shift(24); F['dtop24']=df.toppos-df.toppos.shift(24); F['crowd']=df.crowd; F['toppos']=df.toppos
    F['f']=df.flast*100; F['fmin72']=(df.flast*100).rolling(72,min_periods=8).min()
    F['snet24']=df.snet.rolling(24,min_periods=18).sum()/df.sqv.rolling(24,min_periods=18).sum()
    F['fnet24']=df.fnet.rolling(24,min_periods=18).sum()/df.qv.rolling(24,min_periods=18).sum()
    F['vrel']=df.qv/df.qv.rolling(168,min_periods=72).mean().shift(1)
    F['from_lo90']=c/df.l.rolling(2160,min_periods=720).min()-1
    F['qv24']=df.qv.rolling(24).sum()
    return F
def events(F):
    E={}
    E['S1 сквіз: фанд<=-0.05, OI+15%/24г, ціна не падає -> ЛОНГ']=((F.f<=-0.05)&(F.oi24>=0.15)&(F.r24>=0),'L')
    E['S1b те саме -> ШОРТ (контроль)']=((F.f<=-0.05)&(F.oi24>=0.15)&(F.r24>=0),'S')
    E['S2 натовп шортить ріст -> ЛОНГ']=((F.dcrowd24<=-0.3)&(F.r24>=0.05),'L')
    E['S2b те саме -> ШОРТ']=((F.dcrowd24<=-0.3)&(F.r24>=0.05),'S')
    E['S3 OI+20% у боковику -> ЛОНГ']=((F.oi24>=0.2)&(F.r24.abs()<0.03),'L')
    E['S3b OI+20% у боковику -> ШОРТ']=((F.oi24>=0.2)&(F.r24.abs()<0.03),'S')
    E['S4 злив -10%/4г з OI -10% -> ЛОНГ']=((F.r4<=-0.10)&(F.oi4<=-0.10),'L')
    E['S4b злив -10%/4г без падіння OI -> ЛОНГ']=((F.r4<=-0.10)&(F.oi4>-0.03),'L')
    E['S5 +20%/24г і OI -10%/6г -> ШОРТ']=((F.r24>=0.20)&(F.oi6<=-0.10),'S')
    E['S5b +20%/24г і OI росте -> ШОРТ']=((F.r24>=0.20)&(F.oi6>=0.05),'S')
    E['S6 топи +0.3/24г, ціна ±3% -> ЛОНГ']=((F.dtop24>=0.3)&(F.r24.abs()<0.03),'L')
    E['S6b топи -0.3/24г, ціна ±3% -> ШОРТ']=((F.dtop24<=-0.3)&(F.r24.abs()<0.03),'S')
    E['S7 спот купує >10%, фьючі ні -> ЛОНГ']=((F.snet24>0.10)&(F.fnet24<=0),'L')
    E['S7b спот купує >10% (будь-що) -> ЛОНГ']=((F.snet24>0.10),'L')
    E['S8 фандинг повернувся в 0 після пампу -> ШОРТ']=((F.fmin72<-0.03)&(F.f>=0)&(F.r168>=0.30),'S')
    E['S8b памп +30%/7д, фандинг ще мінус -> ШОРТ']=((F.f<-0.03)&(F.r168>=0.30),'S')
    E['S9 запал: обсяг x5, година +5%, біля дна -> ЛОНГ']=((F.vrel>=5)&(F.r1>=0.05)&(F.from_lo90<0.4),'L')
    E['S9b обсяг x5, година +5%, далеко від дна -> ЛОНГ']=((F.vrel>=5)&(F.r1>=0.05)&(F.from_lo90>=0.6),'L')
    E['S9c обсяг x5, година +5%, далеко від дна -> ШОРТ']=((F.vrel>=5)&(F.r1>=0.05)&(F.from_lo90>=0.6),'S')
    return E
def trades(df,mask,side,stop=0.08,tp=0.12,hold=72,cool=24):
    idx=np.flatnonzero(mask.values); c=df.c.values; h=df.h.values; l=df.l.values; fr=df.fr.values; t=df.index.values
    out=[]; free=-1; n=len(c)
    for i in idx:
        if i<=free or i+hold>=n: continue
        e=c[i]; pnl=None; j=i
        for j in range(i+1,i+hold+1):
            hh=h[j]/e-1; ll=l[j]/e-1
            if side=='S':
                if hh>=stop: pnl=-stop; break
                if ll<=-tp: pnl=tp; break
            else:
                if ll<=-stop: pnl=-stop; break
                if hh>=tp: pnl=tp; break
        if pnl is None: pnl=(c[j]/e-1)*(-1 if side=='S' else 1)
        fund=fr[i+1:j+1].sum(); fp=fund if side=='S' else -fund
        out.append((t[i],pnl,fp,pnl+fp-0.001,j-i)); free=j+cool
    return out
