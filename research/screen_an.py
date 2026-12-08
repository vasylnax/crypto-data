"""Аналіз таблиці угод /tmp/trades3y.pkl за правилами з HYPOTHESES.md."""
import numpy as np, pandas as pd, sys, warnings; warnings.filterwarnings('ignore')
R=pd.read_pickle('/tmp/trades3y.pkl'); R['lqv']=np.log10(R.qv24); R['loi']=np.log10(R.oiusd.clip(lower=1))
num=['f','fmin72','f_chg24','r1','r4','r6','r24','r72','r168','rel','oi4','oi6','oi24','oi72','loi','oi_turn','crowd','toppos','topacc','dcrowd24','dtop24','snet24','fnet24','vrel','from_lo90','lqv',
     'hi72','hi168','wick','range1','sigma','basis','spot_share','up_streak','breadth','mkt24','nsig_h','nsig24','btc24','btc168','btc720','prev_p','prev_gap','dip','delay','age']
binf={'S8':R.S8,'S1b':R.S1b,'S5':R.S5,'два сетапи разом':R.ntag>=2,'є спот на Binance':R.hasspot==1,'серійна':R.serial==1,'сигнал ще горів':R.still,'година виплати фандингу':R.fundhour==1,
      'вихідні (сб, нд)':R.dow>=5,'фандинг раз на 8 год':R.fint==8,'фандинг щогодини':R.fint==1,'попередня угода по монеті — мінус':R.prev_p<0,
      'UTC 00–08':R.hour<8,'UTC 08–16':(R.hour>=8)&(R.hour<16),'UTC 16–24':R.hour>=16}
def tstat(a,b):
    return (a.mean()-b.mean())/np.sqrt(a.var()/len(a)+b.var()/len(b)) if len(a)>5 and len(b)>5 else np.nan
out=[]
for c in num:
    x=R[c]; ok=x.notna()&np.isfinite(x)
    if ok.sum()<600: continue
    q1,q2=x[ok].quantile([1/3,2/3]); lo=ok&(x<=q1); hi=ok&(x>q2); mid=ok&~lo&~hi
    if hi.sum()<150 or lo.sum()<150: continue
    d=R.p[hi].mean()-R.p[lo].mean()
    yd=[R.p[hi&(R.yi==k)].mean()-R.p[lo&(R.yi==k)].mean() for k in range(3)]
    hd=[R.p[hi&(R.half==k)].mean()-R.p[lo&(R.half==k)].mean() for k in range(6)]
    out.append((c,'третини',R.p[lo].mean(),R.p[mid].mean(),R.p[hi].mean(),d,yd,sum(np.sign(h)==np.sign(d) for h in hd),tstat(R.p[hi],R.p[lo]),int(lo.sum()),int(hi.sum()),q1,q2))
for c,m in binf.items():
    m=m.fillna(False).astype(bool); 
    if m.sum()<100 or (~m).sum()<100: continue
    d=R.p[m].mean()-R.p[~m].mean()
    yd=[R.p[m&(R.yi==k)].mean()-R.p[~m&(R.yi==k)].mean() for k in range(3)]
    hd=[R.p[m&(R.half==k)].mean()-R.p[~m&(R.half==k)].mean() for k in range(6)]
    out.append((c,'так/ні',R.p[~m].mean(),np.nan,R.p[m].mean(),d,yd,sum(np.sign(h)==np.sign(d) for h in hd),tstat(R.p[m],R.p[~m]),int((~m).sum()),int(m.sum()),np.nan,np.nan))
O=pd.DataFrame(out,columns=['ознака','тип','низ','середина','верх','різниця','по роках','піврічь','t','n_низ','n_верх','q1','q2'])
O['роки']=[sum(np.sign(v)==np.sign(d) for v in yd if np.isfinite(v)) for yd,d in zip(O['по роках'],O['різниця'])]
O['канд']=(O['роки']==3)&(O['піврічь']>=5)&(O.t.abs()>=3)&(O['різниця'].abs()>=0.006)
O=O.reindex(O.t.abs().sort_values(ascending=False).index)
pd.set_option('display.width',250)
print('ознак перевірено:',len(O),'| кандидатів за правилами:',int(O['канд'].sum()))
for _,r in O.iterrows():
    print('%s %-34s низ %+.2f%% | сер %s | верх %+.2f%% | різн %+.2f | роки %s (%d/3) | піврічь %d/6 | t %+.1f | n %d/%d%s'%('★' if r['канд'] else ' ',r['ознака'],r['низ']*100,('%+.2f%%'%(r['середина']*100)) if np.isfinite(r['середина']) else '  —  ',r['верх']*100,r['різниця']*100,
        '/'.join('%+.1f'%(v*100) for v in r['по роках']),r['роки'],r['піврічь'],r['t'],r['n_низ'],r['n_верх'],(' | межі %.3g / %.3g'%(r['q1'],r['q2'])) if np.isfinite(r['q1']) else ''))
