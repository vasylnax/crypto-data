import json, glob, os
import numpy as np, pandas as pd
X=pd.read_pickle('research/bt_X.pkl')
D='data/bt'
# path-based short win: -20% before +15% within 30d
sw={}
for fn in glob.glob(f'{D}/*USDT.json'):
    sym=os.path.basename(fn)[:-5]
    if sym=='BTCUSDT': continue
    d=json.load(open(fn)); s=pd.DataFrame(d['spot'],columns=['day','o','h','l','c','qv','net','n']).set_index('day')
    c=s.c.values; h=s.h.values; l=s.l.values
    res={}
    for i in range(len(c)-30):
        r=0.0
        for j in range(1,31):
            if h[i+j]/c[i]-1>=0.15: r=0.0; break
            if l[i+j]/c[i]-1<=-0.20: r=1.0; break
        res[s.index[i]]=r
    sw[sym]=res
X['swin']=[sw.get(s,{}).get(i,np.nan) for s,i in zip(X.sym,X.index)]
X=X[X.swin.notna()]
X=X[(X.index%3)==0]
base=X.swin.mean()
print('N',len(X),'short base win %.3f'%base)
def show(name,m):
    s=X[m]; print(f"{name:50s} n={len(s):5d} swin={s.swin.mean():.3f} lift={s.swin.mean()/base:.2f} med_ret30={s.fret30.median():+.3f}")
up=X.btc_ma50==1; dn=X.btc_ma50==0
show('ALL',X.swin.notna()); show('BTC>MA50',up); show('BTC<MA50',dn)
for reg,m0 in (('DOWN',dn),('UP',up)):
    print('--',reg)
    show(' tops exit d7<-0.5',m0&(X.d_toppos7<-0.5))
    show(' tops exit d2<-0.3',m0&(X.d_toppos2<-0.3))
    show(' crowd flips long d7>+0.15',m0&(X.d_crowd7>0.15))
    show(' crowd>1.5',m0&(X.crowd>1.5)); show(' crowd<0.7',m0&(X.crowd<0.7))
    show(' spot net14 < -3%',m0&(X.net14_vol<-0.03)); show(' spot net14 > +3%',m0&(X.net14_vol>0.03))
    show(' bounced from_lo90>60%',m0&(X.from_lo90>0.6))
    show(' ret30 > +20% (pumped)',m0&(X.ret30>0.2))
    show(' ret30 < -30% (already dumped)',m0&(X.ret30<-0.3))
    show(' lower_highs',m0&(X.lower_highs==1))
    show(' OI up >10% & ret7<0',m0&(X.d_oi7>0.1)&(X.ret7<0))
    show(' fund7>0.006',m0&(X.fund7>0.006)); show(' fund7<-0.02',m0&(X.fund7<-0.02))
    show(' COMBO: tops exit7 & crowd up',m0&(X.d_toppos7<-0.3)&(X.d_crowd7>0.05))
    show(' COMBO: bounced>40% & lower_highs',m0&(X.from_lo90>0.4)&(X.lower_highs==1))
    show(' COMBO: tops exit7 & bounced>30%',m0&(X.d_toppos7<-0.3)&(X.from_lo90>0.3))
cols=['net30_vol','net14_vol','pos14','rs14','rs30','ret30','ret7','from_lo90','from_hi90','crowd','d_crowd7','toppos','d_toppos7','d_toppos2','topacc','d_oi7','oi_spotvol','fvol_spotvol','fund7','higher_lows','lower_highs','reclaim20','btc_ret30']
def auc(x,y):
    m=x.notna()&y.notna(); x=x[m]; y=y[m]; r=x.rank(); n1=y.sum(); n0=len(y)-n1
    return (r[y==1].sum()-n1*(n1+1)/2)/(n1*n0)
print('\nAUC для шорту (DOWN режим)')
S=X[dn]
for c in sorted(cols,key=lambda c:-abs(auc(S[c],S.swin)-0.5))[:12]: print(f"  {c:14s} {auc(S[c],S.swin):.3f}")
# time split tree in DOWN regime
from sklearn.tree import DecisionTreeClassifier, export_text
days=np.sort(X.index.unique()); cut=days[int(len(days)*0.66)]
S=S.dropna(subset=cols); tr=S[S.index<cut]; te=S[S.index>=cut]
t=DecisionTreeClassifier(max_depth=3,min_samples_leaf=120,random_state=0).fit(tr[cols],tr.swin)
print('\nDOWN tree train',len(tr),'test',len(te),'base tr %.3f te %.3f'%(tr.swin.mean(),te.swin.mean()))
print(export_text(t,feature_names=cols,decimals=3))
te=te.assign(leaf=t.apply(te[cols])); tr=tr.assign(leaf=t.apply(tr[cols]))
print(pd.DataFrame({'tr_n':tr.groupby('leaf').size(),'tr_w':tr.groupby('leaf').swin.mean(),'te_n':te.groupby('leaf').size(),'te_w':te.groupby('leaf').swin.mean(),'te_ret':te.groupby('leaf').fret30.median()}).round(3))
X.to_pickle('research/bt_Xs.pkl')
