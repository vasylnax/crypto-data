import sys, pickle; import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, pandas as pd, st_lib as S, ws2_search as W, ws2_deep as Dp
X,O,ci,t,yr,tr,te,tix,base=W.prep(); full=tr|te; names=np.array(S.all_names()); half=np.searchsorted(Dp.HB,t,side='right')
unk=~np.isfinite(X['lcap'])
for lab,m in (('навчання',tr),('перевірка',te)):
    print('%s: рядків без капіталізації %.1f%%; монет без кап. %d із %d'%(lab, unk[m].mean()*100, len(set(ci[m&unk])), len(set(ci[m]))))
u=pd.Series(ci[te&unk]).value_counts(); print('перевірка, монети без кап. (рядків): '+', '.join('%s %d%s'%(names[k][:-4],v,'†' if X['tail'][np.flatnonzero(ci==k)[0]]>0 else '') for k,v in u.head(40).items()))
print('  † = знято з торгів до кінця даних; таких серед монет без кап. у перевірці: %d із %d'%(sum(X['tail'][np.flatnonzero(ci==k)[0]]>0 for k in u.index), len(u)))
# L1 без умови OI/кап: відомі проти невідомих
def ev(m): return S.dedup_rows(ci,t,np.flatnonzero(m),168)
e=S.exit_index(1,0.3,1.0,720)
m3=full&(np.nan_to_num(X['from_lo90'],nan=-9)>=0.865)&(np.nan_to_num(X['maxpump90'],nan=9e9)<=0.895)&(np.nan_to_num(X['lr'],nan=-9)>0.39)
for lab,mm in (('три умови L1 без OI/кап., капіталізація відома',m3&~unk),('те саме, капіталізація НЕВІДОМА',m3&unk),('L1 повний (OI/кап >= 0.2)',m3&(np.nan_to_num(X['om'])>=0.2))):
    for pl,pm in (('навчання',yr<2),('перевірка',yr==2)):
        i=ev(mm&pm); v=O[1][i,e].astype(float); x=v-base[1][tix[i],e]
        print('  %-50s %s: %5d угод %+6.2f%% (надл. %+5.2f, t %.1f)'%(lab,pl,len(i),v.mean()*100 if len(i) else np.nan,x.mean()*100 if len(i) else np.nan,S.tweek(x,t[i]) if len(i)>5 else np.nan))
# кандидати простішими словами, по піврічях
def rep(lab,m,side,e):
    i=ev(full&m); v=O[side][i,e].astype(float); x=v-base[side][tix[i],e]; hh=half[i]
    print('%s: %d угод %+.2f%% (надл. %+.2f, t %.1f) | '%(lab,len(i),v.mean()*100,x.mean()*100,S.tweek(x,t[i]))+' | '.join('%s: %d, %+.1f%% (надл. %+.1f)'%(Dp.HN[k],(hh==k).sum(),v[hh==k].mean()*100,x[hh==k].mean()*100) if (hh==k).sum() else '%s: 0'%Dp.HN[k] for k in range(6)))
    return i
ge=lambda f,th: np.nan_to_num(X[f],nan=-np.inf)>=th; le=lambda f,th: np.nan_to_num(X[f],nan=np.inf)<=th
print()
rep('ШОРТ натовп >= 2.87 і OI >= $12.6 млн, стоп 50 / тейк 50% / 30 діб', ge('crowd',2.873)&ge('loi',7.1004), -1, S.exit_index(-1,0.5,0.5,720))
rep('ШОРТ натовп >= 2.87 і OI >= $12.6 млн, стоп 30 / тейк 30% / 14 діб', ge('crowd',2.873)&ge('loi',7.1004), -1, S.exit_index(-1,0.3,0.3,336))
rep('ШОРТ натовп >= 2.46 і OI >= $12.6 млн, стоп 30 / тейк 30% / 14 діб', ge('crowd',2.4618)&ge('loi',7.1004), -1, S.exit_index(-1,0.3,0.3,336))
rep('ЛОНГ OI <= $3.45 млн і фандинг 7 діб >= 0.287%, БЕЗ умови на кап. (усі монети), стоп 50 / тейк 100% / 30 діб', le('loi',6.5383)&ge('fsum168',0.287), 1, S.exit_index(1,0.5,1.0,720))
rep('ЛОНГ те саме, стоп 30 / тейк 100% / 30 діб', le('loi',6.5383)&ge('fsum168',0.287), 1, S.exit_index(1,0.3,1.0,720))
rep('ШОРТ №21 серійний памп, стоп 30 / тейк 15% / 14 діб', ge('dtop24',0.2069)&le('snet24',-0.042)&ge('npump90',3), -1, S.exit_index(-1,0.3,0.15,336))
# базовий «шорт будь-чого» і «лонг будь-чого» по піврічях (30 діб, стоп 50 / тейк 50)
for side,e,lab in ((-1,S.exit_index(-1,0.5,0.5,720),'шорт будь-чого, стоп 50 / тейк 50% / 30 діб'),(1,S.exit_index(1,0.5,1.0,720),'лонг будь-чого, стоп 50 / тейк 100% / 30 діб')):
    print(lab+': '+' | '.join('%s %+.1f%%'%(Dp.HN[k], O[side][full&(half==k),e].mean()*100) for k in range(6)))
