#!/usr/bin/env python3
"""MTM для short+long (фильтр move_local>=thr), фикс. размер, полное ГО, плечо LEV."""
import pickle, sys, numpy as np, pandas as pd

BASE='/home/user/projects/tqa-f/research/h6-fibretr/'
CACHE=BASE+'ampl_boost/_m1cache'
SHORT=BASE+'grid_v3_causal_out_{y}_1.csv'
LONG=BASE+'grid_v3_causal_out_{y}_-1.csv'
CFG=tuple(sys.argv[3:7]) if len(sys.argv)>=7 else ('lim0_10','not0',2.0,0.5)
CFG=(CFG[0],CFG[1],float(CFG[2]),float(CFG[3]))
LEV=40.0; START=100000.0; RISK=0.01
THR=float(sys.argv[1]) if len(sys.argv)>1 else 3.0
RISK=float(sys.argv[2]) if len(sys.argv)>2 else 0.01

def load_pair(p):
    b=pickle.load(open(f'{CACHE}/{p}_m1.pkl','rb'))
    return pd.DataFrame({'ts':[x['ts'] for x in b],'px':[x['prc'] for x in b]})

def run_year(y):
    gs=pd.read_csv(SHORT.format(y=y),parse_dates=['ts','ts_exit'])
    gl=pd.read_csv(LONG.format(y=y),parse_dates=['ts','ts_exit'])
    q=(gs['entry']==CFG[0])&(gs['mask']==CFG[1])&(gs['satr']==CFG[2])&(gs['depth']==CFG[3])
    gs=gs[q].reset_index(drop=True)
    ql=(gl['entry']==CFG[0])&(gl['mask']==CFG[1])&(gl['satr']==CFG[2])&(gl['depth']==CFG[3])
    gl=gl[ql].reset_index(drop=True)
    gs['side']='s'; gl['side']='l'
    gs['ml']=(gs['lev']-gs['tp'])/0.5; gl['ml']=(gl['tp']-gl['lev'])/0.5
    gs['atr']=(gs['stop']-gs['lev'])/2.0; gl['atr']=(gl['lev']-gl['stop'])/2.0
    gs=gs[gs['ml']/gs['atr']>=THR]; gl=gl[gl['ml']/gl['atr']>=THR]
    gs=gs[abs(gs['stop']-gs['lev'])/gs['lev']>=5*gs['spr']/100]
    gl=gl[abs(gl['stop']-gl['lev'])/gl['lev']>=5*gl['spr']/100]
    g=pd.concat([gs,gl],ignore_index=True).sort_values('ts')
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
        tr.append((r['pair'],i0,i1,r['lev'],ex,r['spr'],abs(r['stop']-r['lev']),r['side']))
    tr.sort(key=lambda x:x[1]); obi={}
    for t in tr: obi.setdefault(t[1],[]).append(t)
    eq=START; mu=0.0; op=[]; fil=0; skip=0
    eqarr=np.zeros(len(grid))
    for i in range(len(grid)):
        keep=[]
        for o in op:
            if i>=o[0]:
                if o[6]=='s': eq+=o[4]*(o[2]-o[3])/o[2]
                else: eq+=o[4]*(o[3]-o[2])/o[2]
                eq-=o[4]*o[5]/100.0; mu-=o[4]/LEV
            else: keep.append(o)
        op=keep
        for t in obi.get(i,[]):
            p,i0,i1,en,ex,spr,sd,side=t
            if i1<=i or sd<=0 or en<=0: continue
            nom=START*RISK/(sd/en)
            if mu+nom/LEV>eq:
                skip+=1; continue
            mu+=nom/LEV; op.append((i1,p,en,ex,nom,spr,side)); fil+=1
        pnl=0.0
        for o in op:
            if o[6]=='s': pnl+=o[4]*(o[2]-pxg[o[1]][i])/o[2]
            else: pnl+=o[4]*(pxg[o[1]][i]-o[2])/o[2]
        eqarr[i]=eq+pnl
    peak=np.maximum.accumulate(eqarr)
    dd=((eqarr-peak)/peak).min()
    ret=(eqarr[-1]/eqarr[0]-1)*100
    print(f'{y} thr={THR}: n={len(tr)} filled={fil} gate={skip} ret={ret:+.1f}% MaxDD={dd*100:.2f}%')

for y in [2025,2026]: run_year(y)
