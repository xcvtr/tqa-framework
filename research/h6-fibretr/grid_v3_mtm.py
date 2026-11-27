#!/usr/bin/env python3
"""MTM-анализ v3-сигналов (lim0_10 all satr2.0 depth0.5) на M1-сетке.

Честный портфельный MTM (риск-фикс, не компаунд):
- размер сделки: риск = 1% equity на стоп: nom = equity * 0.01 / (stop_dist/entry)
- ГО-гейт: маржа = nom/40 (плечо 40); открываем, если margin_used + nom/40 <= equity
- mark-to-market по M1 close; закрытие по уровню (tp/stop/horizon close)
- net = pnl_gross - nom*spr_pct/100
"""
import pickle, sys, numpy as np, pandas as pd

CACHE='/home/user/projects/tqa-f/research/h6-fibretr/ampl_boost/_m1cache'
OUT='/home/user/projects/tqa-f/research/h6-fibretr/grid_v3_out_{y}.csv'

CFG=('lim0_10','all',2.0,0.5)
LEV=40.0; START=100_000.0; RISK=0.01

def load_pair(p):
    b=pickle.load(open(f'{CACHE}/{p}_m1.pkl','rb'))
    return pd.DataFrame({'ts':[x['ts'] for x in b],'px':[x['prc'] for x in b]})

def run_year(y):
    g=pd.read_csv(OUT.format(y=y), parse_dates=['ts','ts_exit'])
    q=(g['entry']==CFG[0])&(g['mask']==CFG[1])&(g['satr']==CFG[2])&(g['depth']==CFG[3])
    g=g[q].copy().sort_values('ts')
    pairs=sorted(g['pair'].unique())
    m1={p:load_pair(p) for p in pairs}
    grid=np.unique(np.concatenate([m1[p]['ts'].values for p in pairs]))
    tmin=g['ts'].min().to_datetime64(); tmax=g['ts_exit'].max().to_datetime64()
    grid=grid[(grid>=tmin)&(grid<=tmax)]
    gi={p:m1[p]['ts'].values for p in pairs}
    px={p:m1[p]['px'].values for p in pairs}
    tr=[]
    for _,r in g.iterrows():
        i0=int(np.searchsorted(grid, r['ts'].to_datetime64()))
        i1=int(np.searchsorted(grid, r['ts_exit'].to_datetime64()))
        ex=r['tp'] if r['rsn']=='take' else (r['stop'] if r['rsn']=='stop' else r['lev'])
        sd=abs(r['stop']-r['lev'])
        tr.append((r['pair'], i0, i1, r['lev'], ex, r['spr'], sd))
    tr.sort(key=lambda x:x[1])
    open_by_idx={}
    for t in tr:
        open_by_idx.setdefault(t[1],[]).append(t)
    eq=START; eqarr=np.zeros(len(grid)); margin_used=0.0
    open_pos=[]; filled=0; skipped=0
    # px на глобальной сетке per-pair: последняя цена пары <= grid[i]
    pxg={}
    for p in pairs:
        idx=np.searchsorted(gi[p], grid, side='right')-1
        idx=np.clip(idx,0,len(px[p])-1)
        pxg[p]=px[p][idx]
    for i in range(len(grid)):
        keep=[]
        for o in open_pos:
            if i>=o[0]:
                pnl=o[4]*(o[2]-o[3])/o[2] - o[4]*o[5]/100.0
                eq+=pnl; margin_used-=o[4]/LEV
            else:
                keep.append(o)
        open_pos=keep
        for t in open_by_idx.get(i,[]):
            p,i0,i1,en,ex,spr,sd=t
            if i1<=i: continue
            if sd<=0 or en<=0: continue
            nom=START*RISK/(sd/en)   # фикс. размер от старта — БЕЗ реинвеста
            if margin_used+nom/LEV>eq:
                nom=(eq-margin_used)*LEV
                if nom<=0: skipped+=1; continue
            margin_used+=nom/LEV
            open_pos.append((i1,p,en,ex,nom,spr))
            filled+=1
        pnl=0.0
        for o in open_pos:
            pnl+=o[4]*(o[2]-pxg[o[1]][i])/o[2]
        eqarr[i]=eq+pnl
    dd=((eqarr-np.maximum.accumulate(eqarr))/np.maximum.accumulate(eqarr)).min()
    ret=(eqarr[-1]/eqarr[0]-1)*100
    print(f'{y}: сделок={len(tr)} открыто={filled} гейт_срезал={skipped} ret={ret:+.1f}% MaxDD={dd*100:.2f}% (риск 1%/стоп, M1 MTM)')
    np.save(f'/tmp/mtm_{y}.npy', np.vstack([grid.astype("datetime64[s]").astype("int64"), eqarr]).T)
    return filled, skipped, ret, dd

if __name__=='__main__':
    for y in [2025,2026]:
        run_year(y)
