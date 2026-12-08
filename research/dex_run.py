"""DEX проти ф'ючерсу перед ракетою: гіпотези X1–X4 (research/HYPOTHESES.md)."""
import gzip, json, glob, os, sys
import numpy as np, pandas as pd
sys.path.insert(0,'research'); import bth_lib as L
ev_rows=[]; base_rows=[]; skipped={}
for fn in sorted(glob.glob('/tmp/dex/*.json.gz')):
    d=json.load(gzip.open(fn,'rt')); sym=d['s']; mult=d['cg'].get('mult',1)
    H=pd.DataFrame(d['hourly'],columns=['t','o','h','l','c','v']) if d['hourly'] else pd.DataFrame(columns=['t','o','h','l','c','v'])
    if len(H)<500: skipped[sym]='мало історії пулу'; continue
    H['hh']=H.t//3600; H=H.drop_duplicates('hh').set_index('hh').sort_index()
    fp=f'/tmp/bth_local/{sym}.npz'
    if not os.path.exists(fp): skipped[sym]='немає ф\'ючерсу'; continue
    F=L.load(fp)
    j=H.join(F[['c','qv']].rename(columns={'c':'fc'}),how='inner')
    if len(j)<300: skipped[sym]='немає перетину'; continue
    ratio=(j.c*mult/j.fc).median()
    if not (0.85<ratio<1.18): skipped[sym]='ціна пулу не збігається з ф\'ючерсом (x%.2f)'%ratio; continue
    # X1: обсяг за 6 год проти середнього погодинного за попередні 7 діб — DEX і ф'ючерс
    dv=H.v.reindex(range(int(H.index.min()),int(H.index.max())+1)).fillna(0)
    r_dex=(dv.rolling(6).mean()/dv.rolling(168).mean().shift(6))
    fv=F.qv; r_fut=(fv.rolling(6).mean()/fv.rolling(168).mean().shift(6))
    base=pd.DataFrame({'rd':r_dex,'rf':r_fut}).dropna(); base=base[np.isfinite(base.rd)]
    base_rows.append(base.assign(s=sym).iloc[::6])
    for e in d['events']:
        t0h=e['t']; row={'s':sym,'t':t0h,'gain':e['peak']/e['px']-1,'liq':d['pool']['liq']}
        row['rd']=r_dex.get(t0h,np.nan); row['rf']=r_fut.get(t0h,np.nan)
        D=pd.DataFrame(e['dex5'],columns=['t','o','h','l','c','v']); Fu=pd.DataFrame(e['fut5'],columns=['t','o','h','l','c','v'])
        if len(D)>300 and len(Fu)>300:
            D['c']*=mult; D=D.drop_duplicates('t').set_index('t').sort_index(); Fu=Fu.drop_duplicates('t').set_index('t').sort_index()
            t0=t0h*3600
            g=np.arange(t0-24*3600,t0+36*3600,300)
            dc=D.c.reindex(g,method='ffill',limit=6); fc=Fu.c.reindex(g,method='ffill',limit=2)
            ok=dc.notna()&fc.notna()
            if ok.sum()>300:
                pre=(g>=t0-12*3600)&(g<t0-2*3600)
                if dc[pre].notna().sum()>30 and fc[pre].notna().sum()>30:
                    Rd=np.nanmedian(dc[pre]); Rf=np.nanmedian(fc[pre])
                    after=g>=t0-2*3600
                    for thr in (0.05,0.10,0.20):
                        cd=np.flatnonzero(after&(dc.values>=Rd*(1+thr))); cf=np.flatnonzero(after&(fc.values>=Rf*(1+thr)))
                        if len(cd) and len(cf): row['lead%d'%int(thr*100)]=(g[cf[0]]-g[cd[0]])/60       # хвилин: плюс = DEX раніше
                    prem=(dc/fc-1)
                    row['prem24']=np.nanmedian(prem[(g>=t0-24*3600)&(g<t0)]); row['prem2']=np.nanmedian(prem[(g>=t0-2*3600)&(g<t0)])
                    row['prem_abs']=np.nanmedian(np.abs(prem[(g>=t0-24*3600)&(g<t0)]))
        ev_rows.append(row)
E=pd.DataFrame(ev_rows); B=pd.concat(base_rows)
print('монет придатних:',E.s.nunique(),'подій:',len(E),'| відкинуто:',len(skipped)); print(skipped)
print('\n=== X1: обсяг за 6 год перед стартом проти звичайного (у скільки разів) ===')
for col,name in (('rd','DEX'),('rf','ф\'ючерс')):
    e=E[col].dropna(); b=B[col].dropna()
    print(f'  {name:8s} перед ракетою: медіана x{e.median():.2f}, частка >=3x: {(e>=3).mean()*100:4.1f}% (n={len(e)}) | звичайні години: медіана x{b.median():.2f}, частка >=3x: {(b>=3).mean()*100:4.1f}%')
both=E.dropna(subset=['rd','rf'])
print('  DEX >=3x, а ф\'ючерс <2x (DEX сам по собі):',int(((both.rd>=3)&(both.rf<2)).sum()),'з',len(both),'| обидва >=3x:',int(((both.rd>=3)&(both.rf>=3)).sum()),'| лише ф\'ючерс >=3x:',int(((both.rf>=3)&(both.rd<2)).sum()))
bb=B.dropna(); print('  у звичайні години: DEX>=3x & фьюч<2x: %.1f%%'%(((bb.rd>=3)&(bb.rf<2)).mean()*100))
# точність: якщо DEX обсяг >=3x — як часто далі ракета? (подій/годин)
print('\n=== X2: хто перший перетинає поріг на 5-хвилинках (плюс = DEX раніше, хвилин) ===')
for thr in (5,10,20):
    x=E['lead%d'%thr].dropna()
    print(f'  +{thr}%: подій {len(x)} | DEX раніше на >=5 хв: {(x>=5).mean()*100:.0f}% | одночасно: {(x==0).mean()*100:.0f}% | ф\'ючерс раніше на >=5 хв: {(x<=-5).mean()*100:.0f}% | медіана {x.median():+.0f} хв | DEX раніше на >=30 хв: {(x>=30).mean()*100:.0f}% , ф\'ючерс раніше на >=30 хв: {(x<=-30).mean()*100:.0f}%')
print('\n=== X3: премія DEX до ф\'ючерсу перед стартом ===')
p=E.dropna(subset=['prem24'])
print(f'  подій {len(p)} | медіана премії за добу до старту {p.prem24.median()*100:+.2f}% | частка з премією > +1%: {(p.prem24>0.01).mean()*100:.0f}% | з дисконтом < -1%: {(p.prem24<-0.01).mean()*100:.0f}% | за 2 год до старту: > +1%: {(p.prem2>0.01).mean()*100:.0f}% , < -1%: {(p.prem2<-0.01).mean()*100:.0f}% | типове відхилення {p.prem_abs.median()*100:.2f}%')
print('\n=== X4: розмір пулу (сьогоднішній!) і сила ривка ===')
q=E.dropna(subset=['liq','gain']); print('  кореляція рангів ліквідність/ривок: %.2f (n=%d)'%(q[['liq','gain']].corr(method='spearman').iloc[0,1],len(q)))
for lo,hi in ((0,2e5),(2e5,6e5),(6e5,2e6),(2e6,1e12)):
    z=q[(q.liq>=lo)&(q.liq<hi)]; print(f'  пул ${lo/1e3:.0f}k–{hi/1e3:.0f}k: подій {len(z)}, медіанний ривок +{z.gain.median()*100:.0f}%' if len(z) else '')
E.to_pickle('research/dex_events_res.pkl')
