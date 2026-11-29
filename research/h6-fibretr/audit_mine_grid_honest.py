#!/usr/bin/env python3
"""HONEST grid-v3: фиксим два бага грида и пересчитываем net по дефолт CFG.
FIX1 (look-ahead): fill ищем только с бара end_j+1 (сигнал известен на закрытии end_j).
FIX2 (gap-through): SHORT требует h>=lev AND l<=lev; LONG требует l<=lev AND h>=lev.
Считаем gross/net для дефолт-(lim0_10,not0,satr2.0,depth0.5) на 3 парах 2026,
сравниваем original vs honest по n/mean/WR/sum.
"""
import sys, numpy as np, pandas as pd
BASE='/home/user/projects/tqa-f/research/h6-fibretr/'
sys.path.insert(0, BASE)
import grid_v3_causal as G

YEAR=2026; pairs=['eurusd','gbpusd','usdjpy']
RR=0.1; SA=2.0; DEP=0.5   # дефолт CFG

def run_side(pair):
    bars=G.load_bars(pair); df=G.resample(bars)
    h,l,c,a=df['h'].values,df['l'].values,df['c'].values,G.atr_arr(df)
    n=len(c); tsarr=df.index; spr=G.get_spread_pct(pair,float(df['c'].median()))
    imp=G.find_impulses_causal(df)
    res={'orig':[],'honest':[]}
    for _,r in imp.iterrows():
        side=int(r['dir']); i1=int(r['i1']); peak_i=int(r['peak_i']); end_j=int(r['end_j'])
        if side==1:
            pt=float(h[peak_i]); move=pt-float(l[i1])
            if pt<=0 or move<=0: continue
            lev=pt-RR*move
            # ORIG
            j0=None
            for j in range(end_j, min(end_j+1+G.W,n)):
                if l[j]<=lev: j0=j;break
            if j0 is not None:
                en=lev; ae=a[j0] if np.isfinite(a[j0]) and a[j0]>0 else a[i1]
                st=en+SA*ae; tp=en-DEP*move
                ex=None;rsn=None
                for j in range(j0+1,min(j0+1+G.W,n)):
                    if l[j]<=tp: ex=tp;rsn='take';break
                    if h[j]>=st: ex=st;rsn='stop';break
                if ex is None: k=min(j0+1+G.W,n-1); ex=c[k];rsn='horizon'
                res['orig'].append((en-ex)/en*100)
            # HONEST: старт end_j+1 и касание
            j0=None
            for j in range(end_j+1, min(end_j+1+G.W,n)):
                if h[j]>=lev and l[j]<=lev: j0=j;break
            if j0 is not None:
                en=lev; ae=a[j0] if np.isfinite(a[j0]) and a[j0]>0 else a[i1]
                st=en+SA*ae; tp=en-DEP*move
                ex=None;rsn=None
                for j in range(j0+1,min(j0+1+G.W,n)):
                    if l[j]<=tp: ex=tp;rsn='take';break
                    if h[j]>=st: ex=st;rsn='stop';break
                if ex is None: k=min(j0+1+G.W,n-1); ex=c[k];rsn='horizon'
                res['honest'].append((en-ex)/en*100)
        else:  # long
            pt=float(l[peak_i]); move=pt-float(h[i1])
            if pt<=0 or move>=0: continue
            lev=pt-RR*move; mv2=abs(move)
            j0=None
            for j in range(end_j, min(end_j+1+G.W,n)):
                if h[j]>=lev: j0=j;break
            if j0 is not None:
                en=lev; ae=a[j0] if np.isfinite(a[j0]) and a[j0]>0 else a[i1]
                st=en-SA*ae; tp=en+DEP*mv2
                ex=None;rsn=None
                for j in range(j0+1,min(j0+1+G.W,n)):
                    if h[j]>=tp: ex=tp;rsn='take';break
                    if l[j]<=st: ex=st;rsn='stop';break
                if ex is None: k=min(j0+1+G.W,n-1); ex=c[k];rsn='horizon'
                res['orig'].append((ex-en)/en*100)
            j0=None
            for j in range(end_j+1, min(end_j+1+G.W,n)):
                if l[j]<=lev and h[j]>=lev: j0=j;break
            if j0 is not None:
                en=lev; ae=a[j0] if np.isfinite(a[j0]) and a[j0]>0 else a[i1]
                st=en-SA*ae; tp=en+DEP*mv2
                ex=None;rsn=None
                for j in range(j0+1,min(j0+1+G.W,n)):
                    if h[j]>=tp: ex=tp;rsn='take';break
                    if l[j]<=st: ex=st;rsn='stop';break
                if ex is None: k=min(j0+1+G.W,n-1); ex=c[k];rsn='horizon'
                res['honest'].append((ex-en)/en*100)
    return {k:np.array(v,dtype=float) for k,v in res.items()}

from collections import defaultdict
agg={'orig':defaultdict(list),'honest':defaultdict(list)}
for p in pairs:
    rr=run_side(p)
    for k in ['orig','honest']:
        v=rr[k]
        net=v-G.get_spread_pct(p,0.01)*0  # spr пер-пару, используем ниже
        agg[k]['n'].append(len(v)); agg[k]['mean'].append(float(v.mean()) if len(v) else 0)
        agg[k]['wr'].append(float((v>0).mean()) if len(v) else 0)
    print(p,'orig n=%d mean=%.4f WR=%.0f%% | honest n=%d mean=%.4f WR=%.0f%%'%(
        len(rr['orig']),rr['orig'].mean() if len(rr['orig']) else 0,100*(rr['orig']>0).mean() if len(rr['orig']) else 0,
        len(rr['honest']),rr['honest'].mean() if len(rr['honest']) else 0,100*(rr['honest']>0).mean() if len(rr['honest']) else 0))
tot_o=np.concatenate([run_side(p)['orig'] for p in pairs]); tot_h=np.concatenate([run_side(p)['honest'] for p in pairs])
print('\n=== 3 pairs combined (gross %, net not incl spr) ===')
print('ORIG  : n=%d mean=%.4f WR=%.0f%% sum=%.1f'%(len(tot_o),tot_o.mean(),100*(tot_o>0).mean(),tot_o.sum()))
print('HONEST: n=%d mean=%.4f WR=%.0f%% sum=%.1f'%(len(tot_h),tot_h.mean(),100*(tot_h>0).mean(),tot_h.sum()))
print('\nInflation of sum: %.1fx (orig/honest)'%(tot_o.sum()/max(tot_h.sum(),1e-9)))
