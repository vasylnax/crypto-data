"""Рівні ліквідацій, оцінені з приросту OI: гіпотези L1–L5 (research/HYPOTHESES.md)."""
import sys, glob, os; sys.path.insert(0,'research')
import bth_lib as L, numpy as np, pandas as pd
exec(open('research/bd_run.py').read().split("DATA={}")[0].split("import bth_lib as L, numpy as np, pandas as pd")[1])   # sim()
W=168; LEV=(10,25,50)
def liq(df):
    c=df.c.values; h=df.h.values; l=df.l.values; oi=df.oi.values; n=len(c)
    d=np.r_[0,np.diff(oi)]; d=np.where(np.isfinite(d)&(d>0),d,0)*c/len(LEV)
    up=np.zeros(n); dn=np.zeros(n); MH=np.full(n,-np.inf); ML=np.full(n,np.inf)
    for k in range(1,W+1):
        # позиції, відкриті в годину i-k; з того часу пройшли години i-k+1..i
        hs=np.r_[np.full(k-1,np.nan),h[:n-k+1]] if k>1 else h
        ls=np.r_[np.full(k-1,np.nan),l[:n-k+1]] if k>1 else l
        MH=np.fmax(MH,hs); ML=np.fmin(ML,ls)
        pc=np.r_[np.full(k,np.nan),c[:n-k]]; dd=np.r_[np.zeros(k),d[:n-k]]
        for lv in LEV:
            s=pc*(1+0.9/lv); g=pc*(1-0.9/lv)
            up+=np.where((s>MH)&(s<=c*1.10),dd,0); dn+=np.where((g<ML)&(g>=c*0.90),dd,0)
    den=oi*c
    return up/den, dn/den
def first(df,H=72,x=0.10):
    c=df.c.values; h=df.h.values; l=df.l.values; n=len(c); res=np.zeros(n)   # +1: спершу +10%, -1: спершу -10%, 0: нічого/обидва в одну годину
    done=np.zeros(n,bool)
    for k in range(1,H+1):
        hh=np.r_[h[k:],np.full(k,np.nan)]; ll=np.r_[l[k:],np.full(k,np.nan)]
        u=(hh>=c*(1+x)); d=(ll<=c*(1-x))
        res=np.where(~done&u&~d,1,np.where(~done&d&~u,-1,res)); done|=u|d
    return res
DATA={}; rows=[]
for fn in sorted(glob.glob('/tmp/bth_local/*.npz')):
    sym=os.path.basename(fn)[:-4]
    if sym in ('BTCUSDT','ETHUSDT','USDCUSDT','BTCDOMUSDT'): continue
    try: df=L.load(fn)
    except Exception: continue
    if len(df)<24*40 or df.oi.notna().sum()<24*30: continue
    F=L.feats(df); F['up10'],F['dn10']=liq(df); F['first']=first(df)
    fmax=df.h[::-1].rolling(72,min_periods=72).max()[::-1].shift(-1); F['up72']=fmax/df.c-1
    F['fwd24']=df.c.shift(-24)/df.c-1
    DATA[sym]=(df,F)
    m=(F.qv24>3e6)&F.up10.notna()&F.up72.notna()
    rows.append(F[m][['up10','dn10','first','up72','fwd24','r24','crowd','from_lo90']].iloc[::4].assign(t=F[m].index[::4],sym=sym))
X=pd.concat(rows); mid=int(X.t.median()); A=X[X.t<mid]
qu=lambda p: float(A.up10.quantile(p)); u25,u50,u75=qu(.25),qu(.5),qu(.75)
print('монет',len(DATA),'рядків',len(X),'| up10 квартилі %.3f / %.3f / %.3f | dn10 медіана %.3f'%(u25,u50,u75,A.dn10.median()))
H=lambda m: (X[m&(X.t<mid)], X[m&(X.t>=mid)])
def touch(name,m):
    out=[]
    for P in H(m):
        up=(P['first']==1).mean()*100; dn=(P['first']==-1).mean()*100; out.append('+10%% першим %.1f%% / -10%% першим %.1f%% (n=%d)'%(up,dn,len(P)))
    print(f'  {name:34s} 1п: {out[0]} | 2п: {out[1]}')
print('\n=== L1 магніт: що ціна зачепить першим за 72 год ===')
T=X.up10>-1; touch('усі години',T); touch('up10 верхня чверть',X.up10>u75); touch('up10 нижня чверть',X.up10<u25)
dq=float(A.dn10.quantile(.75)); touch('dn10 верхня чверть',X.dn10>dq); touch('up10 > 1.5 dn10',X.up10>1.5*X.dn10); touch('dn10 > 1.5 up10',X.dn10>1.5*X.up10)
print('\n=== L2 рух за 24 год ===')
for name,m in (('усі',T),('up10 > 1.5 dn10',X.up10>1.5*X.dn10),('dn10 > 1.5 up10',X.dn10>1.5*X.up10),('up10 верхня чверть',X.up10>u75)):
    a,b=H(m&X.fwd24.notna()); print('  %-22s 1п %+.2f%% (медіана %+.2f%%) | 2п %+.2f%% (медіана %+.2f%%)'%(name,a.fwd24.mean()*100,a.fwd24.median()*100,b.fwd24.mean()*100,b.fwd24.median()*100))
print('\n=== L3/L4 ракета +100% за 72 год (за попередню добу < +20%) ===')
R=X[X.r24<0.2]; y=R.up72>=1.0
def rk(name,m):
    m=m.reindex(R.index).fillna(False) if hasattr(m,'reindex') else m; s=[]
    for half in (R.t<mid,R.t>=mid):
        b=y[half].mean(); mm=m&half; s.append('%.2f%% (у %.1f раза, n=%d, покриває %.0f%%)'%(y[mm].mean()*100,y[mm].mean()/b if b else 0,mm.sum(),100*(y&mm).sum()/max((y&half).sum(),1)))
    print(f'  {name:44s} 1п {s[0]} | 2п {s[1]}')
print('  звичайна година: 1п %.2f%% | 2п %.2f%%'%(y[R.t<mid].mean()*100,y[R.t>=mid].mean()*100))
rk('up10 верхня чверть',R.up10>u75); rk('up10 нижня чверть',R.up10<u25); rk('up10 > 1.5 dn10',R.up10>1.5*R.dn10)
rk('натовп у шортах (crowd<0.8)',R.crowd<0.8); rk('натовп у шортах (crowd<1)',R.crowd<1); rk('натовп у лонгах (crowd>2)',R.crowd>2)
rk('шорти (crowd<0.8) і up10 верхня чверть',(R.crowd<0.8)&(R.up10>u75)); rk('шорти (crowd<1) і up10 верхня чверть',(R.crowd<1)&(R.up10>u75))
rk('шорти (crowd<1) і up10 > медіани',(R.crowd<1)&(R.up10>u50)); rk('лонги (crowd>2) і up10 верхня чверть',(R.crowd>2)&(R.up10>u75))
print('\n=== L5 шорт-сетапи з ліміткою +2% ===')
def run(name,cond):
    tr=[]
    for sym,(df,F) in DATA.items():
        m=(cond(F)&(F.qv24>3e6)&F.up10.notna()).fillna(False)
        if m.any(): tr+=sim(df,m,'S',lim=0.02)
    if not tr: print('  ',name,'немає'); return
    t=np.array([x[0] for x in tr]); p=np.array([x[1] for x in tr])
    a=p[t<mid]; b=p[t>=mid]; print('  %-34s n=%5d разом %+.2f%% | 1п %+.2f%% (n=%d) | 2п %+.2f%% (n=%d)'%(name,len(p),p.mean()*100,a.mean()*100 if len(a) else 0,len(a),b.mean()*100 if len(b) else 0,len(b)))
allS=lambda F:(((F.fmin72<-0.03)&(F.f>=0)&(F.r168>=0.30))|((F.f<=-0.05)&(F.oi24>=0.15)&(F.r24>=0))|((F.r24>=0.20)&(F.oi6<=-0.10)))&(F.f>=-0.15)
run('три сетапи, усі',allS); run('… up10 верхня чверть',lambda F:allS(F)&(F.up10>u75)); run('… up10 середина',lambda F:allS(F)&(F.up10<=u75)&(F.up10>=u25)); run('… up10 нижня чверть',lambda F:allS(F)&(F.up10<u25))
run('… up10 > 1.5 dn10',lambda F:allS(F)&(F.up10>1.5*F.dn10)); run('… dn10 > 1.5 up10',lambda F:allS(F)&(F.dn10>1.5*F.up10))
