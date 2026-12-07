import sys, pickle, glob, gzip, json, os; sys.path.insert(0,'research')
import bt3_lib as L, pandas as pd, numpy as np
X,P=pickle.load(open('research/bt3.pkl','rb'))
X=X[(X.ret30.abs()<20)&(X.from_lo90<50)]
# --- ширина ринку для пробою з бази
BRK=(X.reclaim20==1)&(X.from_lo90<0.4)
n_day=X.groupby(level=0).size(); b_day=BRK.groupby(level=0).sum()
br5=(b_day.rolling(5,min_periods=1).sum()/n_day).rename('br5')      # частка монет із пробоєм із бази за 5 днів
X=X.join(br5)
Xl=X[X.qv30>2e6]
R=lambda n,m,s,**k: L.rep(Xl,P,n,m,s,**k)
m=(Xl.reclaim20==1)&(Xl.from_lo90<0.4)
print('=== Пробій із бази + ширина ринку (частка монет із таким пробоєм за 5 днів) ===')
print('квантилі br5 у дні сигналів:',Xl[m].br5.quantile([.1,.25,.5,.75,.9]).round(3).to_dict())
for lo,hi in ((0,0.02),(0.02,0.05),(0.05,0.10),(0.10,0.20),(0.20,1)):
    R(f'ЛОНГ пробій із бази, ширина {lo:.2f}-{hi:.2f}',m&(Xl.br5>=lo)&(Xl.br5<hi),'L')
R('ЛОНГ пробій із бази, ширина>=0.10 & BTC>MA50',m&(Xl.br5>=0.10)&(Xl.btc_ma50==1),'L')
R('ЛОНГ пробій із бази, ширина>=0.10 & BTC<MA50',m&(Xl.br5>=0.10)&(Xl.btc_ma50==0),'L')
R('ЛОНГ будь-яка монета, ширина>=0.10 (контроль)',(Xl.br5>=0.10),'L')
R('ЛОНГ від дна<40% без пробою, ширина>=0.10',(~m)&(Xl.from_lo90<0.4)&(Xl.br5>=0.10),'L')
# --- сліди великих гравців
rows=[]
for fn in glob.glob('data/agg/*USDT.json.gz'):
    d=json.load(gzip.open(fn,'rt')); a=pd.DataFrame(d['rows'],columns=d['cols']).set_index('day'); a=a[~a.index.duplicated()].sort_index()
    s=lambda c,n: a[c].rolling(n,min_periods=int(n*0.7)).sum()
    q14=s('qv',14); F=pd.DataFrame(index=a.index); F['sym']=d['s']
    F['big14']=(s('b5b',14)-s('b5s',14))/q14; F['rel14']=(s('relb',14)-s('rels',14))/q14; F['b20_14']=(s('b20b',14)-s('b20s',14))/q14
    F['sm14']=(s('smb',14)-s('sms',14))/q14; F['net14']=(s('buy',14)-s('sell',14))/q14
    F['absS14']=s('abs_sell',14)/q14; F['absB14']=s('abs_buy',14)/q14; F['absD14']=F.absS14-F.absB14
    F['repb7']=a.repb.rolling(7,min_periods=5).mean(); F['reps7']=a.reps.rolling(7,min_periods=5).mean()
    F['bigshare']=(s('b5b',14)+s('b5s',14))/q14; F['aqv']=q14/14
    rows.append(F)
A=pd.concat(rows).set_index('sym',append=True)
Y=X.set_index('sym',append=True).join(A,how='inner').reset_index('sym')
Y=Y[Y.big14.notna()&(Y.aqv>3e5)]
Y['xr']=Y.fret30-Y.groupby(level=0).fret30.transform('median')
mid=int(np.median(Y.index.unique())); Y['old']=Y.index<mid
print('\n=== СЛІДИ ВЕЛИКИХ ГРАВЦІВ: рядків',len(Y),'монет',Y.sym.nunique(),'| перша половина до',pd.Timestamp('1970-01-01')+pd.Timedelta(days=mid),'===')
def rep(name,mask,side):
    t=L.sim(Y,P,mask,side)
    a=Y[mask]
    if len(t)<40: print(f'{name:50s} угод={len(t)} мало'); return
    o=t[t.day<mid]; n=t[t.day>=mid]; ao=a[a.old]; an=a[~a.old]
    f=lambda z: f'{z.net.mean()*100:+5.1f}%/{(z.net>0).mean():.2f}({len(z)})' if len(z)>=15 else '   —   '
    xm=a.groupby(a.index//30).xr.median(); xc=a.groupby(a.index//30).size(); xm=xm[xc>=30]
    print(f'{name:50s} угод={len(t):5d} сер={t.net.mean()*100:+5.1f}% | 1п {f(o)} 2п {f(n)} | до ринку: 1п {ao.xr.median()*100:+5.1f}% 2п {an.xr.median()*100:+5.1f}% міс вище {int((xm>0).sum())}/{len(xm)}')
q=lambda c,p: Y[Y.old][c].quantile(p)   # пороги тільки з першої половини
T=Y.fret30.notna()
rep('ЛОНГ усі (база)',T,'L'); rep('ШОРТ усі (база)',T,'S')
print('-- H1 великі купують, дрібні продають')
rep('ЛОНГ big14>0 & sm14<0',(Y.big14>0)&(Y.sm14<0),'L')
rep('ЛОНГ big14 топ-20%',Y.big14>q('big14',.8),'L'); rep('ЛОНГ big14 низ-20%',Y.big14<q('big14',.2),'L')
rep('ЛОНГ rel14 топ-20% (топ-1% ордерів)',Y.rel14>q('rel14',.8),'L'); rep('ЛОНГ rel14 низ-20%',Y.rel14<q('rel14',.2),'L')
rep('ЛОНГ (big-small) топ-20%',(Y.big14-Y.sm14)>(Y[Y.old].big14-Y[Y.old].sm14).quantile(.8),'L')
rep('ШОРТ big14 низ-20% (великі продають)',Y.big14<q('big14',.2),'S'); rep('ШОРТ rel14 низ-20%',Y.rel14<q('rel14',.2),'S')
print('-- H2 поглинання продажів біля дна')
rep('ЛОНГ absS14 топ-20%',Y.absS14>q('absS14',.8),'L'); rep('ЛОНГ absS14 топ-20% & від дна<30%',(Y.absS14>q('absS14',.8))&(Y.from_lo90<0.3),'L')
rep('ЛОНГ absD14 топ-20% (поглинають продажі більше)',Y.absD14>q('absD14',.8),'L'); rep('ЛОНГ absD14 топ-20% & від дна<30%',(Y.absD14>q('absD14',.8))&(Y.from_lo90<0.3),'L')
rep('ЛОНГ від дна<30% (контроль)',Y.from_lo90<0.3,'L')
print('-- H3 поглинання покупок після росту')
rep('ШОРТ absB14 топ-20% & ret30>30%',(Y.absB14>q('absB14',.8))&(Y.ret30>0.3),'S'); rep('ШОРТ absD14 низ-20% & ret30>30%',(Y.absD14<q('absD14',.2))&(Y.ret30>0.3),'S')
rep('ШОРТ ret30>30% (контроль)',Y.ret30>0.3,'S'); rep('ШОРТ absD14 низ-20%',Y.absD14<q('absD14',.2),'S')
print('-- H4 алгоритм на купівлю')
rep('ЛОНГ repb7 топ-20%',Y.repb7>q('repb7',.8),'L'); rep('ЛОНГ repb7 топ-5%',Y.repb7>q('repb7',.95),'L'); rep('ЛОНГ repb7-reps7 топ-20%',(Y.repb7-Y.reps7)>(Y[Y.old].repb7-Y[Y.old].reps7).quantile(.8),'L')
rep('ШОРТ reps7 топ-20% (алгоритм продає)',Y.reps7>q('reps7',.8),'S')
print('-- H5 контроль: усі покупки по ринку')
rep('ЛОНГ net14 топ-20%',Y.net14>q('net14',.8),'L'); rep('ЛОНГ net14 низ-20%',Y.net14<q('net14',.2),'L')
print('\nкореляція рангів з надлишком до ринку (1п / 2п):')
for c in ('big14','rel14','b20_14','sm14','net14','absS14','absB14','absD14','repb7','reps7','bigshare'):
    r1=Y[Y.old][[c,'xr']].corr(method='spearman').iloc[0,1]; r2=Y[~Y.old][[c,'xr']].corr(method='spearman').iloc[0,1]
    print(f'  {c:9s} {r1:+.3f} {r2:+.3f}')
