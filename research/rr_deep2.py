import sys, pickle; import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd, st_lib as S, ws2_search as W, ws2_deep as Dp
P=pickle.load(open('/tmp/ws2/sel.pkl','rb')); C=P['C']; R=P['R']
X,O,ci,t,yr,tr,te,tix,base=W.prep(); full=tr|te; names=S.all_names()
Q={f:[c for c in C if c[0]==f] for f in ('loi','lcap','fsum168','crowd','rng24','dtop24','snet24','npump90')}
for f,v in Q.items(): print(f, [(op, round(th,4)) for _,op,th in v])
def ev(conds, extra=None):
    m=full.copy()
    for f,op,th in conds:
        x=X[f]; m&=(np.nan_to_num(x,nan=np.inf)<=th) if op=='<=' else (np.nan_to_num(x,nan=-np.inf)>=th)
    if extra is not None: m&=extra
    return S.dedup_rows(ci,t,np.flatnonzero(m),168)
def st(idx, side, e):
    v=O[side][idx,e].astype(float); x=v-base[side][tix[idx],e]; a=yr[idx]<2; b=yr[idx]==2
    f=lambda q: ('%4d: %+6.2f%% (надл. %+5.2f)'%(q.sum(), v[q].mean()*100, x[q].mean()*100)) if q.sum() else '   0'
    return 'навчання %s | перевірка %s, t надл. %.1f'%(f(a), f(b), S.tweek(x[b],t[idx][b]) if b.sum()>5 else np.nan)
EL=lambda s,tp,h: S.exit_index(1,s,tp,h); ES=lambda s,tp,h: S.exit_index(-1,s,tp,h)
print('\n=== №17 ЛОНГ: малий OI + мала кап. + фандинг 7 діб ===')
b17=[('loi','<=',Q['loi'][1][2]),('lcap','<=',Q['lcap'][0][2]),('fsum168','>=',Q['fsum168'][-1][2])]
print('пороги:', [(f,op,round(th,3)) for f,op,th in b17])
i17=ev(b17)
print('виходи (той самий вхід):')
for s_,tp,h in ((0.5,1.0,720),(0.3,1.0,720),(0.2,1.0,720),(0.5,2.0,720),(0.5,1e9,720),(0.5,0.5,720),(0.3,0.5,720),(0.5,1.0,336),(0.3,1.0,336),(0.3,0.5,336),(0.2,0.5,168),(0.1,0.2,72)):
    print('   %-30s %s'%(S.exit_names(1)[EL(s_,tp,h)], st(i17,1,EL(s_,tp,h))))
for k,nm in ((89-9+3*1+2,'трейлінг 25% / 30 діб'),(89-9+3*2+2,'трейлінг 40% / 30 діб')):
    print('   %-30s %s'%(S.exit_names(1)[k], st(i17,1,k)))
print('сусідні пороги (стоп 50 / тейк 100% / 30 діб):')
e=EL(0.5,1.0,720)
for a in Q['loi'][:3]:
    print('   OI <= $%.1f млн: %s'%(10**a[2]/1e6, st(ev([a,b17[1],b17[2]]),1,e)))
for a in Q['lcap'][:3]:
    print('   кап. <= $%.0f млн: %s'%(10**a[2]/1e6, st(ev([b17[0],a,b17[2]]),1,e)))
for a in Q['fsum168'][-3:]:
    print('   фандинг 7 діб >= %.3f%%: %s'%(a[2], st(ev([b17[0],b17[1],a]),1,e)))
print('без кожної умови:')
print('   без OI:       ', st(ev([b17[1],b17[2]]),1,e)); print('   без кап.:     ', st(ev([b17[0],b17[2]]),1,e)); print('   без фандингу: ', st(ev([b17[0],b17[1]]),1,e))
print('   OI + фандинг, капіталізація НЕВІДОМА (монет немає на CoinGecko):', st(ev([b17[0],b17[2]], extra=~np.isfinite(X['lcap'])),1,e))
print('   OI + фандинг, капіталізація відома і > $102 млн:', st(ev([b17[0],b17[2]], extra=np.nan_to_num(X['lcap'])>Q['lcap'][0][2]),1,e))
print('   лише фандинг 7 діб >= 0.287 (усі монети):', st(ev([b17[2]]),1,e))
print('\n=== №21 ШОРТ: серійний памп + топи в лонг + спот продає ===')
b21=[c for c in C if (c[0]=='dtop24' and c[1]=='>=')][-1:]+[c for c in C if (c[0]=='snet24' and c[1]=='<=')][:1]+[c for c in C if (c[0]=='npump90' and c[1]=='>=')][-1:]
r21=[r for r in pickle.load(open('/tmp/ws2/test.pkl','rb')) if r['side']<0 and r['e']==ES(0.5,0.15,336)][0]; b21=[C[a] for a in r21['rule']]; print('пороги:', [(f,op,round(th,4)) for f,op,th in b21]); i21=ev(b21)
for s_,tp,h in ((0.5,0.15,336),(0.3,0.15,336),(0.2,0.15,336),(0.1,0.15,336),(0.5,0.30,336),(0.3,0.30,336),(0.2,0.30,336),(0.5,0.15,168),(0.3,0.15,168),(0.2,0.15,72),(0.1,0.15,72),(0.5,0.5,720),(0.3,0.3,720)):
    print('   %-30s %s'%(S.exit_names(-1)[ES(s_,tp,h)], st(i21,-1,ES(s_,tp,h))))
print('без кожної умови (стоп 50 / тейк 15% / 14 діб):'); e=ES(0.5,0.15,336)
for k in range(3):
    print('   без «%s»: %s'%(S.FN[b21[k][0]], st(ev([b21[j] for j in range(3) if j!=k]),-1,e)))
print('\n=== №26 ШОРТ: натовп у лонгах + розмах + великий OI ===')
r26=[r for r in pickle.load(open('/tmp/ws2/test.pkl','rb')) if r['side']<0 and r['ok'] and C[r['rule'][0]][0]=='crowd'][0]; b26=[C[a] for a in r26['rule']]; print('пороги:', [(f,op,round(th,4)) for f,op,th in b26]); i26=ev(b26)
for s_,tp,h in ((0.5,0.5,720),(0.3,0.5,720),(0.2,0.5,720),(0.5,0.3,720),(0.3,0.3,720),(0.5,0.5,336),(0.3,0.3,336),(0.2,0.3,168),(0.1,0.15,72)):
    print('   %-30s %s'%(S.exit_names(-1)[ES(s_,tp,h)], st(i26,-1,ES(s_,tp,h))))
e=ES(0.5,0.5,720); print('без кожної умови:')
for k in range(3):
    print('   без «%s»: %s'%(S.FN[b26[k][0]], st(ev([b26[j] for j in range(3) if j!=k]),-1,e)))
print('   лише натовп >= 2.87:', st(ev([b26[0]]),-1,e)); 
for a in Q['crowd']:
    if a[1]=='>=': print('   натовп >= %.2f + OI >= $12.6 млн: %s'%(a[2], st(ev([a,b26[2]]),-1,e)))
pickle.dump(dict(i17=i17,i21=i21,i26=i26,b17=b17,b21=b21,b26=b26),open('/tmp/ws2/cand_idx.pkl','wb'))
