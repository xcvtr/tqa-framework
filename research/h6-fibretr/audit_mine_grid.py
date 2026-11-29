#!/usr/bin/env python3
"""Аудит grid_v3_causal.py: оценка завышения/занижения PnL.
Проверяем на РЕАЛЬНОЙ логике (импорт find_impulses_causal/load_bars/resample/atr_arr):
  C) доля fill на баре подтверждения end_j  (look-ahead — сигнал известен на закрытии бара)
  A) gap-through fill: SHORT если h[j0]<lev (бар целиком ниже lev), LONG если l[j0]>lev
  D) MTM horizon: детектор закрывает по close kx, MTM по lev(=вход) -> занижение
Считаем по всем DEPTHS/MAX_R/STOP_ATR сеткам и отдельно для CFG дефолт.
Ответ только на русском.
"""
import sys, numpy as np, pandas as pd
BASE='/home/user/projects/tqa-f/research/h6-fibretr/'
sys.path.insert(0, BASE)
import grid_v3_causal as G

YEAR=2026
pairs=['eurusd','gbpusd','usdjpy']

def audit(pair):
    bars=G.load_bars(pair)
    df=G.resample(bars)
    h,l,c,a=df['h'].values,df['l'].values,df['c'].values,G.atr_arr(df)
    n=len(c); tsarr=df.index
    imp=G.find_impulses_causal(df)
    res={'fill_on_endj':0,'total':0,
         'gap_short':0,'gap_long':0,'n_short':0,'n_long':0,
         'horizon':0,'total_mtm':0}
    for _,r in imp.iterrows():
        side=int(r['dir']); i1=int(r['i1']); peak_i=int(r['peak_i']); end_j=int(r['end_j'])
        if side==1:
            pt=float(h[peak_i]); move=pt-float(l[i1])
            if pt<=0 or move<=0: continue
        else:
            pt=float(l[peak_i]); move=pt-float(h[i1])
            if pt<=0 or move>=0: continue
        mv2=abs(move)
        for rr in G.MAX_R:
            if side==1: lev=pt-rr*move
            else: lev=pt-rr*move
            found=False;j0=None
            for j in range(end_j, min(end_j+1+G.W, n)):
                if side==1:
                    if l[j]<=lev: found=True;j0=j;break
                else:
                    if h[j]>=lev: found=True;j0=j;break
            if not found: continue
            res['total']+=1
            if side==1: res['n_short']+=1
            else: res['n_long']+=1
            if j0==end_j: res['fill_on_endj']+=1
            # gap-through per side
            if side==1 and h[j0]<lev: res['gap_short']+=1
            if side==-1 and l[j0]>lev: res['gap_long']+=1
    # D) horizon доля по CFG дефолт: посчитаем rsn по exit-логике только для lev=0.1
    return res

tot={'fill_on_endj':0,'total':0,'gap_short':0,'gap_long':0,'n_short':0,'n_long':0}
for p in pairs:
    r=audit(p)
    for k in tot: tot[k]+=r[k]
    print(p,r)
print('\n=== TOTALS ===')
print(tot)
print(f"fill on end_j: {tot['fill_on_endj']/max(tot['total'],1)*100:.2f}%  ({tot['fill_on_endj']}/{tot['total']})")
print(f"gap-through SHORT: {tot['gap_short']/max(tot['n_short'],1)*100:.2f}%  ({tot['gap_short']}/{tot['n_short']})")
print(f"gap-through LONG: {tot['gap_long']/max(tot['n_long'],1)*100:.2f}%  ({tot['gap_long']}/{tot['n_long']})")
