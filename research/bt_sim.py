"""Реалістична симуляція угод: вхід на закритті дня сигналу, стоп/тейк по денних хаях/лоях (якщо обидва в один день — рахуємо стоп),
вихід по часу через 30 днів, фандинг реально сплачений/отриманий, комісія 0.1%. Одна відкрита угода на монету."""
import json, glob, os
import numpy as np, pandas as pd
X=pd.read_pickle('research/bt_XS.pkl')
D='data/bt'
P={}
for fn in glob.glob(f'{D}/*USDT.json'):
    sym=os.path.basename(fn)[:-5]
    d=json.load(open(fn)); s=pd.DataFrame(d['spot'],columns=['day','o','h','l','c','qv','net','n']).set_index('day')
    f=pd.DataFrame(d['fund'] or [[0,0]],columns=['ts','fr']); f['day']=f.ts//86400
    s['fsum']=f.groupby('day').fr.sum(); s['fsum']=s.fsum.fillna(0)
    P[sym]=s
def sim(mask,side,stop=0.15,tp=0.20,hold=30,gap=0):
    out=[]
    for sym,g in X[mask].groupby('sym'):
        s=P[sym]; idx=list(s.index); pos={d:i for i,d in enumerate(idx)}; free=-1
        for day in sorted(g.index):
            i=pos.get(day)
            if i is None or i<=free or i+1>=len(idx): continue
            e=s.c.values[i]; pnl=None; fund=0.0; j=i
            for j in range(i+1,min(i+hold,len(idx)-1)+1):
                h=s.h.values[j]/e-1; l=s.l.values[j]/e-1; fund+=s.fsum.values[j]
                if side=='S':
                    if h>=stop: pnl=-stop; break
                    if l<=-tp: pnl=tp; break
                else:
                    if l<=-stop: pnl=-stop; break
                    if h>=tp: pnl=tp; break
            if pnl is None: pnl=(s.c.values[j]/e-1)*(-1 if side=='S' else 1)
            fp=fund if side=='S' else -fund
            out.append((sym,day,pnl,fp,pnl+fp-0.001,j-i,g.btc_ma50.loc[day] if not isinstance(g.btc_ma50.loc[day],pd.Series) else g.btc_ma50.loc[day].iloc[0]))
            free=j+gap
    return pd.DataFrame(out,columns=['sym','day','pnl','fund','net','days','up'])
def rep(name,mask,side,**k):
    t=sim(mask,side,**k)
    if len(t)<25: print(f'{name:40s} угод={len(t)} мало'); return
    t['m']=t.day//30; mm=t.groupby('m').net.mean(); mc=t.groupby('m').size(); mm=mm[mc>=3]
    h1=t[t.day<t.day.median()].net.mean(); h2=t[t.day>=t.day.median()].net.mean()
    u=t[t.up==1]; dn=t[t.up==0]
    print(f'{name:40s} угод={len(t):4d} монет={t.sym.nunique():3d} він={ (t.net>0).mean():.2f} сер={t.net.mean()*100:+5.1f}% (ціна {t.pnl.mean()*100:+5.1f} фанд {t.fund.mean()*100:+5.1f}) міс+ {int((mm>0).sum())}/{len(mm)} | 1п {h1*100:+.1f} 2п {h2*100:+.1f} | BTC↑ {u.net.mean()*100:+.1f}({len(u)}) BTC↓ {dn.net.mean()*100:+.1f}({len(dn)})')
A=X.swin.notna()
print('=== ШОРТ (стоп +15%, тейк -20%, до 30 днів) ===')
rep('усі монети завжди (база)',A,'S')
rep('відскок >60% від дна',X.from_lo90>0.6,'S')
rep('відскок >100%',X.from_lo90>1.0,'S')
rep('памп 7д >+30%',X.ret7>0.3,'S')
rep('памп 7д >+50%',X.ret7>0.5,'S')
rep('памп 30д >+50%',X.ret30>0.5,'S')
rep('фандинг <-0.02',X.fund7<-0.02,'S')
rep('фандинг <-0.05',X.fund7<-0.05,'S')
rep('фанд<-0.02 & памп7>+20%',(X.fund7<-0.02)&(X.ret7>0.2),'S')
rep('фанд<-0.02 & відскок>60%',(X.fund7<-0.02)&(X.from_lo90>0.6),'S')
rep('фанд -0.02..0 & памп7>+30%',(X.fund7>-0.02)&(X.ret7>0.3),'S')
rep('фанд>=-0.01 & памп30>+50%',(X.fund7>=-0.01)&(X.ret30>0.5),'S')
rep('топи виходять d7<-0.5 (старе)',X.d_toppos7<-0.5,'S')
rep('відскок>60% & топи виходять (старе)',(X.from_lo90>0.6)&(X.d_toppos7<-0.3),'S')
rep('відскок>60% & ret7<0',(X.from_lo90>0.6)&(X.ret7<0),'S')
rep('відскок>60% & OI падає',(X.from_lo90>0.6)&(X.d_oi7<-0.1),'S')
rep('натовп у лонгу>2 (контроль)',X.crowd>2.0,'S')
print('\n=== ШОРТ, інші стоп/тейк для кращих ===')
for st,tp in ((0.10,0.15),(0.20,0.25),(0.25,0.30),(0.15,0.30)):
    rep(f'памп7>+30% стоп{int(st*100)} тейк{int(tp*100)}',X.ret7>0.3,'S',stop=st,tp=tp)
    rep(f'фанд<-0.02&памп7>20% стоп{int(st*100)} тейк{int(tp*100)}',(X.fund7<-0.02)&(X.ret7>0.2),'S',stop=st,tp=tp)
print('\n=== ЛОНГ (стоп -15%, тейк +20%, до 30 днів) ===')
rep('усі монети завжди (база)',A,'L')
rep('натовп у лонгу >2.0',X.crowd>2.0,'L')
rep('натовп у лонгу >1.5',X.crowd>1.5,'L')
rep('фандинг >+0.008',X.fund7>0.008,'L')
rep('фандинг >=0',X.fund7>=0,'L')
rep('топи >2.0',X.toppos>2.0,'L')
rep('OI/спот високий',X.oi_spotvol>X.oi_spotvol.quantile(0.8),'L')
rep('пробій 20д хаю & від дна<40%',(X.reclaim20==1)&(X.from_lo90<0.4),'L')
rep('біля дна<15% & ret30>-20% (старе)',(X.from_lo90<0.15)&(X.ret30>-0.2),'L')
rep('біля дна & топи>1.5 (старе)',(X.from_lo90<0.15)&(X.toppos>1.5),'L')
rep('спот нетто30>+5% (старе)',X.net30_vol>0.05,'L')
rep('фанд<-0.02 (сквіз-теза)',X.fund7<-0.02,'L')
rep('натовп шорт<0.8 (сквіз-теза)',X.crowd<0.8,'L')
rep('BTC>MA50 усі',X.btc_ma50==1,'L')
rep('BTC>MA50 & фанд>=0 & не відскочила',(X.btc_ma50==1)&(X.fund7>=0)&(X.from_lo90<0.6),'L')
rep('BTC<MA50 усі',X.btc_ma50==0,'L')
