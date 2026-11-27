#!/usr/bin/env python3
"""MTM для подвыборки move_local>=thr (фильтр на настоящий импульс до пика)."""
import pickle, sys, numpy as np, pandas as pd

BASE='/home/user/projects/tqa-f/research/h6-fibretr/'
CACHE=BASE+'ampl_boost/_m1cache'
OUT=BASE+'grid_v3_long_out_{y}.csv'
CFG=('lim0_10','not0',2.0,0.5)
LEV=40.0; START=100000.0; RISK=0.01
THR=float(sys.argv[1]) if len(sys.argv)>1 else 3.0

def load_pair(p):
    b=pickle.load(open(f'{CACHE}/{p}_m1.pkl','rb'))
    return pd.DataFrame({'ts':[x['ts'] for x in b],'px':[x['prc'] for x in b]})

def run_year(y):
    g=pd.read_csv(OUT.format(y=y),parse_dates=['ts','ts_exit'])
    q=(g['entry']==CFG[0])&(g['mask']==CFG[1])&(g['satr']==CFG[2])&(g['depth']==CFG[3])
    g=g[q]
    g['ml']=(g['lev']-g['tp'])/0.5; g['atr']=(g['stop']-g['lev'])/2.0
    g=g[g['ml']/g['atr']>=THR].sort_values('ts')
    pairs=sorted(g['pair'].unique())
    m1={p:load_pair(p) for p in pairs}
    grid=np.unique(np.concatenate([m1[p]['ts'].values for p in pairs]))
    tmin=g['ts'].min().to_datetime64(); tmax=g['ts_exit'].max().to_datetime64()
    grid=grid[(grid>=tmin)&(grid<=tmax)]
    gi={p:m1[p]['ts'].values for p in pairs}; px={p:m1[p]['px'].values for p in pairs}
    pxg={}
    for p in pairs:
        idx=np.searchsorted(gi[p],grid,side='right')-1
        pxg[p]=px[p][np.clip(idx,0,len(px[p])-1)]
    tr=[]
    for _,r in g.iterrows():
        i0=int(np.searchsorted(grid,r['ts'].to_datetime64())); i1=int(np.searchsorted(grid,r['ts_exit'].to_datetime64()))
        ex=r['tp'] if r['rsn']=='take' else (r['stop'] if r['rsn']=='stop' else r['lev'])
        tr.append((r['pair'],i0,i1,r['lev'],ex,r['spr'],abs(r['stop']-r['lev'])))
    tr.sort(key=lambda x:x[1]); obi={}
    for t in tr: obi.setdefault(t[1],[]).append(t)
    eq=START; mu=0.0; op=[]; fil=0; skip=0
    eqarr=np.zeros(len(grid))
    for i in range(len(grid)):
        keep=[]
        for o in op:
            if i>=o[0]:
                eq+=o[4]*(o[3]-o[2])/o[2]-o[4]*o[5]/100.0; mu-=o[4]/LEV
            else: keep.append(o)
        op=keep
        for t in obi.get(i,[]):
            p,i0,i1,en,ex,spr,sd=t
            if i1<=i or sd<=0 or en<=0: continue
            nom=START*RISK/(sd/en)
            if mu+nom/LEV>eq:
                nom=(eq-mu)*LEV
                if nom<=0: skip+=1; continue
            mu+=nom/LEV; op.append((i1,p,en,ex,nom,spr)); fil+=1
        pnl=0.0
        for o in op: pnl+=o[4]*(pxg[o[1]][i]-o[2])/o[2]
        eqarr[i]=eq+pnl
    peak=np.maximum.accumulate(eqarr)
    dd=((eqarr-peak)/peak).min()
    ret=(eqarr[-1]/eqarr[0]-1)*100
    print(f'{y} thr={THR}: n={len(tr)} filled={fil} gate={skip} ret={ret:+.1f}% MaxDD={dd*100:.2f}%')

for y in [2025,2026]: run_year(y)
