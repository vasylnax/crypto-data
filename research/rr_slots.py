import sys; import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd, st_lib as S, l1a_run as A
H=A.load(); names=S.all_names(); m=A.mask(H); G=H[m]; rows=[]
for ci,g in G.groupby('ci'):
    df=S.load_st(names[ci]); df=df.loc[:df.c.last_valid_index()]; t0=int(df.index[0]); tail=bool(g['tail'].iloc[0]>0)
    h,l,c=(df[k].values.astype(np.float64) for k in ('h','l','c')); P=np.cumsum(df.fr.values.astype(np.float64))
    for t,per,qv,x1 in zip(g.t.values,g.per.values,g.lqv.values,g.x1.values):
        r,jx=A.tool(h,l,c,P,int(t)-t0,0.30,1.0,0,0,0,0,0,720,S.COST,S.SLIP,tail)
        if jx>=0: rows.append((int(t),ci,per,r,jx+t0,qv,x1))
Cn=pd.DataFrame(rows,columns=['t','ci','per','r','tx','lqv','x1']); Cn.to_pickle('/tmp/ws2/l1_cand.pkl')
def sim(C,slots,start=0):
    opn={}; last={}; tr=[]
    for t,ci,per,r,tx,_,x1 in C.itertuples(index=False):
        if t<start: continue
        for k in [k for k,v in opn.items() if v<=t]: del opn[k]
        if ci in opn or t<last.get(ci,-10**9)+168: continue
        if len(opn)>=slots: continue
        opn[ci]=tx; last[ci]=t; tr.append((t,per,r,x1))
    return pd.DataFrame(tr,columns=['t','per','r','x1'])
rng=np.random.default_rng(7)
print('слотів | порядок за обсягом: угод, на угоду, нові вікна (угод, %) | 20 випадкових порядків і стартів: на угоду мін / медіана / макс; нові вікна медіана')
for slots in (4,6,8,10,12,16,24,10**6):
    T=sim(Cn.sort_values(['t','lqv'],ascending=[True,False]),slots); nw=T[T.per.isin(A.NEWP)]
    ms=[]; ns=[]; xs=[]
    for k in range(20):
        C2=Cn.assign(u=rng.random(len(Cn))).sort_values(['t','u']).drop(columns='u'); st=int(Cn.t.min()+rng.integers(0,24*60))
        T2=sim(C2,slots,st); ms.append(T2.r.mean()); ns.append(T2.r[T2.per.isin(A.NEWP)].mean()); xs.append(len(T2))
    print('%7s | %4d угод %+6.2f%% | нові %3d: %+6.2f%% | %+.2f / %+.2f / %+.2f%% (угод ~%d) | нові %+.2f%%' % (slots if slots<10**5 else 'без', len(T), T.r.mean()*100, len(nw), nw.r.mean()*100, min(ms)*100, np.median(ms)*100, max(ms)*100, np.median(xs), np.nanmedian(ns)*100))
