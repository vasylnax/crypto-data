import sys, glob, os, pickle; sys.path.insert(0,'research')
import bth_lib as L, numpy as np, pandas as pd
SKIP={'BTCUSDT','ETHUSDT','USDCUSDT','BTCDOMUSDT','DEFIUSDT','FDUSDUSDT'}
res={}; n=0
for fn in sorted(glob.glob('/tmp/bth_local/*.npz')):
    sym=os.path.basename(fn)[:-4]
    if sym in SKIP: continue
    try: df=L.load(fn)
    except Exception: continue
    if len(df)<24*40: continue
    F=L.feats(df); liq=(F.qv24>3e6)
    E=L.events(F)
    E['БАЗА будь-яка година -> ЛОНГ']=(liq,'L'); E['БАЗА будь-яка година -> ШОРТ']=(liq,'S')
    for k,(m,s) in E.items():
        tr=L.trades(df,(m&liq).fillna(False),s)
        if tr: res.setdefault(k,[]).extend((sym,)+x for x in tr)
    n+=1
pickle.dump(res,open('research/bth_res.pkl','wb'))
allt=np.concatenate([[x[1] for x in v] for v in res.values()]); mid=int(np.median([x[1] for x in res['БАЗА будь-яка година -> ЛОНГ']]))
print('монет',n,'| середина періоду',pd.Timestamp('1970-01-01')+pd.Timedelta(hours=mid))
B={}
for k,v in sorted(res.items()):
    t=pd.DataFrame(v,columns=['sym','t','pnl','fund','net','dur'])
    o=t[t.t<mid]; w=t[t.t>=mid]; t['m']=t.t//720; mm=t.groupby('m').net.mean(); mc=t.groupby('m').size(); mm=mm[mc>=5]
    side='L' if 'ЛОНГ' in k else 'S'
    if k.startswith('БАЗА'): B[side]=(o.net.mean(),w.net.mean())
    f=lambda z: f'{z.net.mean()*100:+5.2f}%/{(z.net>0).mean():.2f}({len(z)})' if len(z)>=20 else '    —    '
    top=t.sym.value_counts().iloc[0]/len(t)
    print(f'{k:52s} угод={len(t):6d} монет={t.sym.nunique():3d} сер={t.net.mean()*100:+5.2f}% (ціна {t.pnl.mean()*100:+5.2f} фанд {t.fund.mean()*100:+5.2f}) | 1п {f(o)} 2п {f(w)} | міс+ {int((mm>0).sum())}/{len(mm)} | топ-монета {top:.0%}')
print('база 1п/2п: лонг %+.2f/%+.2f шорт %+.2f/%+.2f'%(B['L'][0]*100,B['L'][1]*100,B['S'][0]*100,B['S'][1]*100))
