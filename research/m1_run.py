"""Хвилинний шорт обвалу параболи (T1, T1s, T2, T0, TA × X1–X3). Дані: гілка bt-m1 (каталог у /tmp/m1dir.txt)."""
import sys, glob, os, gzip, json; sys.path.insert(0,'research')
import bth_lib as L, numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
M1=open('/tmp/m1dir.txt').read().strip(); COST=0.0025; STOPSLIP=0.003
EV=pd.read_pickle('/tmp/collapse.pkl'); EV=EV[EV.rule=='E1'][['sym','t','yi','mult']]
DIRS=['/tmp/bth_y3','/tmp/bth_y2','/tmp/bth_local']; FR={}
def fund(sym,yi):
    k=(sym,yi)
    if k not in FR:
        try: FR[k]=L.load('%s/%s.npz'%(DIRS[yi],sym)).fr
        except Exception: FR[k]=pd.Series(dtype=float)
    return FR[k]
EX={'X1 тейк 4/стоп 6/30 хв':(.04,.06,30),'X2 тейк 6/стоп 8/60 хв':(.06,.08,60),'X3 тейк 10/стоп 10/120 хв':(.10,.10,120)}
def sim(m,o,h,l,c,sig,tp,stop,T,fr):
    out=[]; free=-1; n=len(c)
    for i in np.flatnonzero(sig):
        if i<=free or i+T+2>=n: continue
        e=o[i+1]; p=None
        if not np.isfinite(e) or e<=0: continue
        for j in range(i+1,i+1+T):
            if h[j]>=e*(1+stop): p=-stop-STOPSLIP;break
            if l[j]<=e*(1-tp): p=tp;break
        if p is None: p=1-c[j]/e
        f=0.0
        for H in range(m[i+1]//60+1,m[j]//60+1): f+=float(fr.get(H,0.0))
        out.append((int(m[i+1]),p-COST+f,j-i)); free=j+10
    return out
res={}
for ev in EV.itertuples():
    fn='%s/%s_%d.json.gz'%(M1,ev.sym,ev.t)
    if not os.path.exists(fn): continue
    k=json.load(gzip.open(fn))['k']
    K=pd.DataFrame(k,columns=['m','o','h','l','c','qv','tb']).drop_duplicates('m').set_index('m').sort_index()
    K=K.reindex(range(K.index[0],K.index[-1]+1)); K['c']=K.c.ffill()
    for x in ('o','h','l'): K[x]=K[x].fillna(K.c)
    m=K.index.values;o=K.o.values;h=K.h.values;l=K.l.values;c=K.c.values
    hi240=K.c/K.h.rolling(240,min_periods=120).max()-1; hi60=K.c/K.h.rolling(60,min_periods=30).max()-1
    r60=K.c/K.c.shift(60)-1; r5=K.c/K.c.shift(5)-1; lo15=K.c/K.l.rolling(15).min()-1; nl=K.c<K.l.shift(1).rolling(60).min()
    C=(hi240<=-0.20)&(r60<=-0.05); bounce=(lo15>=0.04)&(r5>=0)
    S={'T1 відскок (як у тебе)':C&bounce,'T1s відскок, -10% від макс. години':(hi240<=-0.20)&(hi60<=-0.10)&bounce,'T2 пробій униз':C&nl,
       'T0 контроль: будь-коли в обвалі':C&pd.Series(m%30==0,index=K.index),'TA антиприклад: ціна за годину росте':(hi240<=-0.20)&(r60>=0.03)&bounce}
    fr=fund(ev.sym,ev.yi); own=ev.sym=='EVAAUSDT'
    for sn,sg in S.items():
        sg=sg.fillna(False).values
        for xn,(tp,stop,T) in EX.items():
            res.setdefault((sn,xn),[]).extend([(ev.yi,ev.sym,own)+x for x in sim(m,o,h,l,c,sg,tp,stop,T,fr)])
import pickle; pickle.dump(res,open('/tmp/m1_res.pkl','wb'))
def show(A,nm):
    if len(A)<30: print('   %-40s мало угод (%d)'%(nm,len(A))); return
    ys=[A.p[A.yi==i].mean()*100 if (A.yi==i).sum()>=10 else np.nan for i in range(3)]; ns=[int((A.yi==i).sum()) for i in range(3)]
    se=A.p.std()/np.sqrt(len(A))*100; bysym=A.groupby('sym').p.sum()
    print('   %-40s n=%5d (%d/%d/%d) | на угоду %+.2f%% ±%.2f | роки %+.2f / %+.2f / %+.2f | плюсових %2.0f%% | серед. час %2.0f хв | монет у плюсі %2.0f%% з %d'%(nm,len(A),ns[0],ns[1],ns[2],A.p.mean()*100,se,ys[0],ys[1],ys[2],(A.p>0).mean()*100,A.mins.mean(),(bysym>0).mean()*100,len(bysym)))
for sn in ('T1 відскок (як у тебе)','T1s відскок, -10% від макс. години','T2 пробій униз','T0 контроль: будь-коли в обвалі','TA антиприклад: ціна за годину росте'):
    print(sn)
    for xn in EX:
        A=pd.DataFrame(res[(sn,xn)],columns=['yi','sym','own','m','p','mins']); B=A[~A.own]
        show(B,xn+' — усі угоди')
        D1=B.sort_values('m').groupby(['sym',B.m//1440]).head(1); show(D1,xn+' — перша за добу')
    A=pd.DataFrame(res[(sn,'X1 тейк 4/стоп 6/30 хв')],columns=['yi','sym','own','m','p','mins']); E=A[A.own]
    if len(E): print('   (EVAA окремо, X1: n=%d, на угоду %+.2f%%, плюсових %.0f%%)'%(len(E),E.p.mean()*100,(E.p>0).mean()*100))
