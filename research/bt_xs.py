"""Крос-секційна перевірка: результат монети мінус медіана всіх монет того ж дня (ринок і BTC прибрані повністю).
Стійкість: частка місяців, де фактор працював у той самий бік."""
import json, glob, os
import numpy as np, pandas as pd
X=pd.read_pickle('research/bt_X.pkl')
D='data/bt'
sw={}
for fn in glob.glob(f'{D}/*USDT.json'):
    sym=os.path.basename(fn)[:-5]
    if sym=='BTCUSDT': continue
    d=json.load(open(fn)); s=pd.DataFrame(d['spot'],columns=['day','o','h','l','c','qv','net','n']).set_index('day')
    c=s.c.values; h=s.h.values; l=s.l.values; res={}
    for i in range(len(c)-30):
        r=0.0
        for j in range(1,31):
            if h[i+j]/c[i]-1>=0.15: r=0.0; break
            if l[i+j]/c[i]-1<=-0.20: r=1.0; break
        res[s.index[i]]=r
    sw[sym]=res
X['swin']=[sw.get(s,{}).get(i,np.nan) for s,i in zip(X.sym,X.index)]
X=X[X.swin.notna()].copy()
X['fret30']=X.fret30.clip(-1,2)
g=X.groupby(level=0)
X['xr']=X.fret30-g.fret30.transform('median')          # надлишок над медіанною монетою дня
X['xs_sw']=X.swin-g.swin.transform('mean')              # надлишок шорт-вінрейту над середнім дня
X['xs_lw']=X.win-g.win.transform('mean')
X['month']=(X.index//30)
X.to_pickle('research/bt_XS.pkl')
print('N',len(X),'монет',X.sym.nunique(),'днів',X.index.nunique(),'місяців',X.month.nunique())
def show(name,m):
    a=X[m]
    if len(a)<150: print(f'{name:38s} n={len(a)} мало'); return
    # по місяцях: чи група гірша за ринок
    mm=a.groupby('month').xr.median(); cnt=a.groupby('month').size(); mm=mm[cnt>=15]
    print(f'{name:38s} n={len(a):5d} монет={a.sym.nunique():3d} | надлишок 30д {a.xr.median():+.3f} | шорт-він {a.xs_sw.mean():+.3f} лонг-він {a.xs_lw.mean():+.3f} | міс. з мінусом {int((mm<0).sum())}/{len(mm)}')
print('\n== ОДИНОЧНІ ФАКТОРИ (мінус = монета гірша за ринок => добре для шорту) ==')
show('відскок від дна >60%',X.from_lo90>0.6)
show('відскок від дна >100%',X.from_lo90>1.0)
show('памп 30д >+20%',X.ret30>0.2)
show('памп 30д >+50%',X.ret30>0.5)
show('памп 7д >+30%',X.ret7>0.3)
show('біля дна <15%',X.from_lo90<0.15)
show('падає 30д <-30%',X.ret30<-0.3)
show('нижчі хаї',X.lower_highs==1)
show('пробій 20д хаю',X.reclaim20==1)
show('топи виходять d7<-0.5',X.d_toppos7<-0.5)
show('топи виходять d2<-0.3',X.d_toppos2<-0.3)
show('топи додають d7>+0.5',X.d_toppos7>0.5)
show('топи в лонгу >2.0',X.toppos>2.0)
show('топи <1.0',X.toppos<1.0)
show('натовп у лонгу >2.0',X.crowd>2.0)
show('натовп у шорті <0.8',X.crowd<0.8)
show('натовп іде в лонг d7>+0.3',X.d_crowd7>0.3)
show('фандинг <-0.02',X.fund7<-0.02)
show('фандинг <-0.05',X.fund7<-0.05)
show('фандинг >+0.008',X.fund7>0.008)
show('OI +30% за 7д',X.d_oi7>0.3)
show('OI -20% за 7д',X.d_oi7<-0.2)
show('OI/спот-обсяг високий (топ 20%)',X.oi_spotvol>X.oi_spotvol.quantile(0.8))
show('фьюч/спот обсяг високий (топ 20%)',X.fvol_spotvol>X.fvol_spotvol.quantile(0.8))
show('спот нетто30 >+5%',X.net30_vol>0.05)
show('спот нетто30 <-5%',X.net30_vol<-0.05)
show('спот нетто7 >+5%',X.net7_vol>0.05)
show('сильніша за BTC 30д >+20%',X.rs30>0.2)
show('слабша за BTC 30д <-20%',X.rs30<-0.2)
print('\n== КОМБІНАЦІЇ ==')
B=X.from_lo90>0.6
show('відскок>60% & фанд<-0.02',B&(X.fund7<-0.02))
show('відскок>60% & фанд>=0',B&(X.fund7>=0))
show('відскок>60% & памп7>+30% (ще летить)',B&(X.ret7>0.3))
show('відскок>60% & ret7<0 (вже розвернулась)',B&(X.ret7<0))
show('відскок>60% & ret7<-10%',B&(X.ret7<-0.1))
show('відскок>60% & нижчі хаї',B&(X.lower_highs==1))
show('відскок>60% & топи виходять',B&(X.d_toppos7<-0.3))
show('відскок>60% & OI росте +30%',B&(X.d_oi7>0.3))
show('відскок>60% & OI падає',B&(X.d_oi7<-0.1))
show('відскок>60% & спот продає',B&(X.net7_vol<-0.03))
show('відскок>60% & спот купує',B&(X.net7_vol>0.03))
show('відскок>60% & натовп лонг>1.5',B&(X.crowd>1.5))
show('відскок>60% & натовп шорт<0.9',B&(X.crowd<0.9))
show('фанд<-0.02 & OI росте',(X.fund7<-0.02)&(X.d_oi7>0.1))
show('фанд<-0.02 & ret7>+20%',(X.fund7<-0.02)&(X.ret7>0.2))
show('фанд<-0.02 & ret7<0',(X.fund7<-0.02)&(X.ret7<0))
print('\n== ЛОНГ-КАНДИДАТИ ==')
N=X.from_lo90<0.15
show('біля дна & ret30>-20%',N&(X.ret30>-0.2))
show('біля дна & фанд>=0',N&(X.fund7>=0))
show('біля дна & топи>1.5',N&(X.toppos>1.5))
show('біля дна & спот продає',N&(X.net30_vol<-0.03))
show('біля дна & вищі лої',N&(X.higher_lows==1))
show('не відскочила(<30%) & фанд>=0 & топи>1.5',(X.from_lo90<0.3)&(X.fund7>=0)&(X.toppos>1.5))
show('пробій 20д хаю & від дна<40%',(X.reclaim20==1)&(X.from_lo90<0.4))
print('\n== сирі вінрейти по режиму (не xs) ==')
for nm,m in (('BTC>MA50',X.btc_ma50==1),('BTC<MA50',X.btc_ma50==0)):
    a=X[m]; print(nm,'лонг-він %.2f шорт-він %.2f'%(a.win.mean(),a.swin.mean()),'| відскок>60%: шорт-він %.2f'%a[a.from_lo90>0.6].swin.mean(),'| не відскок: %.2f'%a[a.from_lo90<=0.6].swin.mean())
