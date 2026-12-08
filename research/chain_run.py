"""Ончейн-перекази перед ракетами: гіпотези C1–C3 (research/HYPOTHESES.md). Дані: /tmp/chain (гілка bt-chain)."""
import gzip, glob, json, collections, numpy as np
ZERO={'0'*40,'0'*36+'dead'}
rows=[]
for fn in sorted(glob.glob('/tmp/chain/*.json.gz')):
    d=json.load(gzip.open(fn)); wins=[w for w in d['wins'] if 'logs' in w]
    if not wins: continue
    allg=[x for w in wins for x in w['logs']]
    cp=collections.defaultdict(set); vol=collections.Counter()
    for b,f,t,v in allg: cp[f].add(t); cp[t].add(f); vol[f]+=v; vol[t]+=v
    # пул/маршрутизатори теж потрапляють у «вузли»; пул — адреса з найбільшим оборотом — виключаю
    pool=max(vol,key=vol.get) if vol else None
    hubs=[a for a,_ in sorted(cp.items(),key=lambda kv:-len(kv[1])) if a not in ZERO and a!=pool][:10]; H=set(hubs)
    vals=np.array([x[3] for x in allg],float); big=np.quantile(vals[vals>0],0.99) if (vals>0).sum()>100 else None
    tot=vals.sum()
    def met(w,a,b):
        """метрики за [a,b) секунд"""
        sp=(w['ts1']-w['ts0'])/max(w['b1']-w['b0'],1); ins=outs=0.0; nb=0; rec=set(); n=0; v=0.0
        for blk,f,t,x in w['logs']:
            ts=w['ts0']+(blk-w['b0'])*sp
            if ts<a or ts>=b: continue
            n+=1; v+=x; rec.add(t)
            if t in H and f not in H: ins+=x
            if f in H and t not in H: outs+=x
            if big and x>=big: nb+=1
        return dict(n=n,vol=v,net=(ins-outs),ins=ins,nb=nb,rec=len(rec))
    ctl={w['t']:w for w in wins if w['kind']=='ctl'}
    for w in wins:
        if w['kind']!='ev': continue
        t0=w['t']*3600; pre=met(w,t0-72*3600,t0); c=ctl.get(w['t'])
        cm=met(c,c['ts1']-72*3600,c['ts1']) if c else None
        early=met(w,w['ts0'],t0-72*3600)   # перші 24 год вікна (96..72 год до старту), у перерахунку на 72 год
        rows.append((d['s'],w['t'],len(w['logs']),pre,cm,early,tot))
print('ракет у вибірці:',len(rows),'| з контрольним вікном:',sum(1 for r in rows if r[4]),'| монет:',len({r[0] for r in rows}))
def rep(name,f,thr):
    a=[(f(r[3]),f(r[4])) for r in rows if r[4]]
    ok=[x>thr*y if y>0 else x>0 for x,y in a]
    b=[(f(r[3]),f(r[5])*3) for r in rows]; ok2=[x>thr*y if y>0 else x>0 for x,y in b]
    print('  %-44s проти контролю: %d з %d | проти попередньої доби (x3): %d з %d'%(name,sum(ok),len(ok),sum(ok2),len(ok2)))
print('C1 чистий приплив на вузли більший, ніж у контролі:'); 
a=[(r[3]['net']/r[6],r[4]['net']/r[6]) for r in rows if r[4]]; print('  ',sum(x>y for x,y in a),'з',len(a),'| знак припливу перед ракетою: плюс у',sum(r[3]['net']>0 for r in rows),'з',len(rows))
rep('C2 великих переказів >= 2x',lambda m:m['nb'],2.0); rep('C3 отримувачів >= 1.5x',lambda m:m['rec'],1.5); rep('(довідково) усіх переказів >= 1.5x',lambda m:m['n'],1.5); rep('(довідково) обсяг переказів >= 2x',lambda m:m['vol'],2.0)
for r in rows: print('  ',r[0],r[1],'логів',r[2],'| до старту: переказів',r[3]['n'],'великих',r[3]['nb'],'отримувачів',r[3]['rec'],'нетто на вузли %+.2f%% обороту'%(100*r[3]['net']/max(r[3]['vol'],1)),'| контроль:',(r[4]['n'],r[4]['nb'],r[4]['rec'],'%+.2f%%'%(100*r[4]['net']/max(r[4]['vol'],1))) if r[4] else '—')
