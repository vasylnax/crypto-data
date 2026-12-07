import pandas as pd, numpy as np
X=pd.read_pickle('research/bt_X.pkl'); X=X[(X.index%3)==0]
base=X.win.mean()
def show(name,m):
    s=X[m]; print(f"{name:55s} n={len(s):5d} win={s.win.mean():.3f} lift={s.win.mean()/base:.2f} med_ret={s.fret30.median():+.3f} med_max={s.fmax30.median():.3f} med_min={s.fmin30.median():.3f}")
up=X.btc_ma50==1; dn=X.btc_ma50==0
show('ALL',X.win.notna())
show('BTC>MA50',up); show('BTC<MA50',dn)
for reg,m0 in (('UP',up),('DOWN',dn)):
    print('--',reg)
    show(' spot net30>2%',m0&(X.net30_vol>0.02)); show(' spot net30<-2%',m0&(X.net30_vol<-0.02))
    show(' crowd<0.8',m0&(X.crowd<0.8)); show(' crowd>1.5',m0&(X.crowd>1.5))
    show(' tops exit d7<-0.5',m0&(X.d_toppos7<-0.5)); show(' tops add d7>0.3',m0&(X.d_toppos7>0.3))
    show(' near lo90 (<10%)',m0&(X.from_lo90<0.1)); show(' reclaim20',m0&(X.reclaim20==1))
    show(' OUR: spot+ & crowd<0.9 & topsAdd',m0&(X.net30_vol>0)&(X.crowd<0.9)&(X.d_toppos7>0))
    show(' OUR+: ...& higher_lows',m0&(X.net30_vol>0)&(X.crowd<0.9)&(X.d_toppos7>0)&(X.higher_lows==1))
    show(' near lo & tops not exiting & fund>=0',m0&(X.from_lo90<0.15)&(X.d_toppos7>-0.1)&(X.fund7>-0.002))
    show(' reclaim20 & tops not exiting',m0&(X.reclaim20==1)&(X.d_toppos7>-0.1))
# simple logistic-like ranking via univariate AUC
from itertools import combinations
def auc(x,y):
    m=x.notna()&y.notna(); x=x[m]; y=y[m]
    r=x.rank(); n1=y.sum(); n0=len(y)-n1
    return (r[y==1].sum()-n1*(n1+1)/2)/(n1*n0)
cols=['net30_vol','net14_vol','net7_vol','pos14','rs7','rs14','rs30','ret30','from_lo90','from_hi90','crowd','d_crowd7','toppos','d_toppos7','d_toppos2','topacc','d_oi7','oi_spotvol','fvol_spotvol','fund7','taker7','btc_ma50','btc_ret30','higher_lows','lower_highs','reclaim20']
print('\nAUC (0.5=нічого, >0.5 = вище значення -> частіше успіх)')
for c in sorted(cols,key=lambda c:-abs(auc(X[c],X.win)-0.5)):
    print(f"  {c:14s} {auc(X[c],X.win):.3f}")
