#!/usr/bin/env python3
"""Честный свип грида: вернуть edge через фильтр силы импульса (MIN_RAT),
ширину стопа (SA), глубину тейка (DEP) и глубину лимитки (RR).
HONEST-логика: fill только с end_j+1 + требование касания (без look-ahead/gap).
Все пары, YEAR. Метрики по паре: n, mean net%, WR, % прибыльных пар.
"""
import sys, numpy as np, pandas as pd, os
BASE='/home/user/projects/tqa-f/research/h6-fibretr/'
sys.path.insert(0, BASE)
import grid_v3_causal as G
YEAR=int(os.environ.get('PRES_YEAR','2026'))
PAIRS=os.environ.get('GRID_PAIRS','eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audcad,audnzd,audjpy,gbpnzd,audchf,euraud,chfjpy,eurgbp,eurchf,eurjpy,eurnzd,eurcad,gbpaud,gbpcad,gbpchf,gbpjpy,usdsgd').split(',')
MIN_RATS=[float(x) for x in sys.argv[1].split(',')] if len(sys.argv)>1 else [5.0,7.0,10.0]
SATS=[float(x) for x in sys.argv[2].split(',')] if len(sys.argv)>2 else [0.5,1.0,2.0,3.0]
DEPS=[float(x) for x in sys.argv[3].split(',')] if len(sys.argv)>3 else [0.2,0.3,0.5]
RRS=[float(x) for x in sys.argv[4].split(',')] if len(sys.argv)>4 else [0.1,0.2,0.38]

def honest_side(df, side, min_rat, rr, sa, dep):
    h,l,c,a=df['h'].values,df['l'].values,df['c'].values,G.atr_arr(df)
    G.MIN_RAT=min_rat
    imp=G.find_impulses_causal(df)
    n=len(c); pnl=[]; rsns=[]
    for _,r in imp.iterrows():
        if int(r['dir'])!=side: continue
        i1=int(r['i1']); peak_i=int(r['peak_i']); end_j=int(r['end_j'])
        if end_j<0 or end_j>=n-1: continue
        if side==1:  # short: шортипик после роста
            pt=float(h[peak_i]); move=pt-float(l[i1])
            if pt<=0 or move<=0: continue
            lev=pt-rr*move
            j0=None
            for j in range(end_j+1, min(end_j+1+G.W,n)):
                if h[j]>=lev and l[j]<=lev: j0=j;break
            if j0 is None: continue
            en=lev; ae=a[j0] if np.isfinite(a[j0]) and a[j0]>0 else a[i1]
            st=en+sa*ae; tp=en-dep*move
            ex=None;rsn=None
            for j in range(j0+1,min(j0+1+G.W,n)):
                if l[j]<=tp: ex=tp;rsn='take';break
                if h[j]>=st: ex=st;rsn='stop';break
            if ex is None: k=min(j0+1+G.W,n-1); ex=c[k];rsn='horizon'
            pnl.append((en-ex)/en*100); rsns.append(rsn)
        else:  # long
            pt=float(l[peak_i]); move=pt-float(h[i1])
            if pt<=0 or move>=0: continue
            lev=pt-rr*move; mv2=abs(move)
            j0=None
            for j in range(end_j+1, min(end_j+1+G.W,n)):
                if l[j]<=lev and h[j]>=lev: j0=j;break
            if j0 is None: continue
            en=lev; ae=a[j0] if np.isfinite(a[j0]) and a[j0]>0 else a[i1]
            st=en-sa*ae; tp=en+dep*mv2
            ex=None;rsn=None
            for j in range(j0+1,min(j0+1+G.W,n)):
                if h[j]>=tp: ex=tp;rsn='take';break
                if l[j]<=st: ex=st;rsn='stop';break
            if ex is None: k=min(j0+1+G.W,n-1); ex=c[k];rsn='horizon'
            pnl.append((ex-en)/en*100); rsns.append(rsn)
    return np.array(pnl,float), rsns

def main():
    data={}
    for p in PAIRS:
        try: data[p]=G.resample(G.load_bars(p))
        except Exception as e: print('skip',p,e); continue
    res=[]
    for minr in MIN_RATS:
        for dep in DEPS:
            for sa in SATS:
                for rr in RRS:
                    pnl_acc=[]; pair_means=[]; rsn_acc=[]
                    for p,df in data.items():
                        for side in (1,-1):
                            pnl,rsns=honest_side(df,side,minr,rr,sa,dep)
                            pnl_acc+=list(pnl); rsn_acc+=rsns
                            if len(pnl): pair_means.append(pnl.mean())
                    if not pnl_acc: continue
                    a=np.array(pnl_acc)
                    take=rsn_acc.count('take'); stop=rsn_acc.count('stop')
                    nt=float(len(a)); mean=float(a.mean()); wr=100*(a>0).mean()
                    cross=100*(np.mean(pair_means)>0)
                    print(f'minr={minr:4.1f} dep={dep:.2f} sa={sa:.1f} rr={rr:.2f}: n={int(nt):5d} mean={mean:+.4f}% WR={wr:4.0f}% take={100*take/nt:3.0f}% stop={100*stop/nt:3.0f}% cross={cross:3.0f}%',flush=True)
                    res.append((minr,dep,sa,rr,nt,mean,wr,cross))
    # топ по mean
    print('\n=== TOP 8 by mean ===')
    for r in sorted(res,key=lambda x:-x[5])[:8]:
        print(f'minr={r[0]:.1f} dep={r[1]:.2f} sa={r[2]:.1f} rr={r[3]:.2f}: n={int(r[4])} mean={r[5]:+.4f}% WR={r[6]:.0f}% cross={r[7]:.0f}%')

if __name__=='__main__':
    main()
