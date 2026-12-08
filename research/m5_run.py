"""«Маса пішла в лонг» під час обвалу (H1–H4): 5-хв метрики + хвилинні свічки."""
import sys, glob, os, gzip, json; sys.path.insert(0,'research')
import bth_lib as L, numpy as np, pandas as pd, warnings; warnings.filterwarnings('ignore')
M1=open('/tmp/m1dir.txt').read().strip(); M5=open('/tmp/m5dir.txt').read().strip(); COST=0.0025; STOPSLIP=0.003
EV=pd.read_pickle('/tmp/collapse.pkl'); EV=EV[EV.rule=='E1'][['sym','t','yi']]
DIRS=['/tmp/bth_y3','/tmp/bth_y2','/tmp/bth_local']; FR={}
def fund(sym,yi):
    if (sym,yi) not in FR:
        try: FR[(sym,yi)]=L.load('%s/%s.npz'%(DIRS[yi],sym)).fr
        except Exception: FR[(sym,yi)]=pd.Series(dtype=float)
    return FR[(sym,yi)]
EX={'X1 тейк 4/стоп 6/30 хв':(.04,.06,30),'X2 тейк 6/стоп 8/60 хв':(.06,.08,60),'X3 тейк 10/стоп 10/120 хв':(.10,.10,120)}
def sim(m,o,h,l,c,idx,tp,stop,T,fr):
    out=[]; free=-1; n=len(c)
    for i in idx:
        if i<=free or i+T+2>=n or i<0: continue
        e=o[i+1]; p=None
        if not np.isfinite(e) or e<=0: continue
        for j in range(i+1,i+1+T):
            if h[j]>=e*(1+stop): p=-stop-STOPSLIP;break
            if l[j]<=e*(1-tp): p=tp;break
        if p is None: p=1-c[j]/e
        f=sum(float(fr.get(H,0.0)) for H in range(m[i+1]//60+1,m[j]//60+1))
        out.append((int(m[i+1]),p-COST+f)); free=j+10
    return out
res={}; cov=0
for ev in EV.itertuples():
    f1='%s/%s_%d.json.gz'%(M1,ev.sym,ev.t); f5='%s/%s_%d.json.gz'%(M5,ev.sym,ev.t)
    if ev.sym=='EVAAUSDT' or not (os.path.exists(f1) and os.path.exists(f5)): continue
    K=pd.DataFrame(json.load(gzip.open(f1))['k'],columns=['m','o','h','l','c','qv','tb']).drop_duplicates('m').set_index('m').sort_index()
    K=K.reindex(range(K.index[0],K.index[-1]+1)); K['c']=K.c.ffill()
    for x in ('o','h','l'): K[x]=K[x].fillna(K.c)
    Q=pd.DataFrame(json.load(gzip.open(f5))['k'],columns=['m','oi','topacc','toppos','crowd','taker']).drop_duplicates('m').set_index('m').sort_index()
    Q=Q[Q.index.isin(K.index)]
    if len(Q)<200 or Q.crowd.notna().sum()<200: continue
    cov+=1
    hi240=(K.c/K.h.rolling(240,min_periods=120).max()-1).reindex(Q.index); p30=(K.c/K.c.shift(30)-1).reindex(Q.index)
    cr=Q.crowd/Q.crowd.shift(6)-1; tp30=Q.toppos/Q.toppos.shift(6)-1; oi30=Q.oi/Q.oi.shift(6)-1; ctx=hi240<=-0.20
    S={'H1 натовп у лонг +15% за 30 хв, OI не падає':ctx&(cr>=0.15)&(oi30>=0),'H2 натовп +10%, топи -3%':ctx&(cr>=0.10)&(tp30<=-0.03),
       'H3 OI +5% при падінні ціни 3%+':ctx&(oi30>=0.05)&(p30<=-0.03),'H4 контроль: натовп -15%':ctx&(cr<=-0.15)}
    m=K.index.values;o=K.o.values;h=K.h.values;l=K.l.values;c=K.c.values; base=m[0]; fr=fund(ev.sym,ev.yi)
    for sn,sg in S.items():
        idx=(Q.index.values[sg.fillna(False).values]-base+1).astype(int)
        for xn,(tp,stop,T) in EX.items():
            res.setdefault((sn,xn),[]).extend([(ev.yi,ev.sym)+x for x in sim(m,o,h,l,c,idx,tp,stop,T,fr)])
print('подій із метриками:',cov)
for sn in ('H1 натовп у лонг +15% за 30 хв, OI не падає','H2 натовп +10%, топи -3%','H3 OI +5% при падінні ціни 3%+','H4 контроль: натовп -15%'):
    print(sn)
    for xn in EX:
        A=pd.DataFrame(res.get((sn,xn),[]),columns=['yi','sym','m','p'])
        if len(A)<30: print('   %-26s мало угод (%d)'%(xn,len(A))); continue
        ys=[A.p[A.yi==i].mean()*100 if (A.yi==i).sum()>=10 else np.nan for i in range(3)]; ns=[int((A.yi==i).sum()) for i in range(3)]
        print('   %-26s n=%4d (%d/%d/%d) | на угоду %+.2f%% ±%.2f | роки %+.2f / %+.2f / %+.2f | плюсових %2.0f%% | монет %d'%(xn,len(A),ns[0],ns[1],ns[2],A.p.mean()*100,A.p.std()/np.sqrt(len(A))*100,ys[0],ys[1],ys[2],(A.p>0).mean()*100,A.sym.nunique()))
