#!/usr/bin/env python3
"""Измеряет одновременность сделок фибо и грид: перекрытие позиций по времени.
Считает интервалы [ts_entry, ts_exit] обеих стратегий на 13 чемпионах и:
  - сколько сделок фибо/грид вообще пересекаются по времени (любая пара),
  - сколько пересечений по ОДНОМУ тикеру (конфликт/взаимодействие на счёте),
  - долю времени, когда обе держат позиции одновременно,
  - распределение перекрытий по стороне (long-long / long-short / short-short / short-long).
"""
import os, sys, importlib, datetime
import numpy as np, pandas as pd
sys.path.insert(0,'/home/user/projects/tqa-f')
sys.path.insert(0,'/home/user/projects/tqa-f/research/h6-fibretr')

PAIRS="eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audjpy,chfjpy,eurgbp,eurjpy,gbpchf,gbpjpy"
YEAR=int(os.environ.get('PRES_YEAR','2026'))

# ---------- фибо: интервалы из make_events (тот же код, что в fibretr_mtm_amp) ----------
import importlib.util, fibretr_mtm_amp as F
F.CACHE=F.CACHE  # not needed for interval extraction
def fibo_intervals():
    trades=[]
    for p in PAIRS.split(','):
        try: bars=F.load_ticker_bars(p, f'{YEAR}-01-01', f'{YEAR}-12-31')
        except Exception: continue
        b15=F.resample(bars)
        for ev in F.make_events(p,b15):
            # (pair,ts_entry,ts_exit,entry,stop,hh,ll,side)
            trades.append((ev[0],ev[1],ev[2],ev[7]))
    return trades

# ---------- грид: интервалы из grid_trades (конец = ej) ----------
def grid_intervals():
    import sweep_fon_fibretr_v2 as SW2
    os.environ['PRES_YEAR']=str(YEAR); importlib.reload(SW2)
    from sweep_fon_fibretr_v2 import Cache
    out=[]
    for p in PAIRS.split(','):
        C=Cache(p)
        for (pair,j0,ej,entry,stop,ex,side) in grid_mtm_amp.grid_trades(C,*grid_mtm_amp.CONF):
            # 'l'=фейд LONG=шорт; 's'=лонг. ts_entry/exit в сек.
            s='s' if side==-1 else 'l'
            out.append((pair,int(C.ts_int[j0]),int(C.ts_int[ej]),s))
    return out

import grid_mtm_amp
f_ = pd.DataFrame(fibo_intervals(),columns=['pair','t0','t1','side'])
g_ = pd.DataFrame(grid_intervals(),columns=['pair','t0','t1','side'])

# одновременность: сделки i и j пересекаются, если t0<tj1 and tj0<ti1
def overlaps(a,b,by_pair=True):
    # a,b: dfs с pair,t0,t1. return list of (pair, side_a, side_b)
    rows=[]
    if by_pair:
        for pr in a['pair'].unique():
            x=a[a['pair']==pr]; y=b[b['pair']==pr]
            if x.empty or y.empty: continue
            for _,r in x.iterrows():
                m=y[(y['t0']<r['t1'])&(r['t0']<y['t1'])&(y['t1']>r['t0'])]
                for _,s in m.iterrows():
                    rows.append((pr,r['side'],s['side']))
    return rows

print(f"YEAR={YEAR}")
print(f"фібо сделок: {len(f_)}, грид сделок: {len(g_)}")
print(f"фибо интервал: {pd.to_datetime(f_['t0'].min(),unit='s')} .. {pd.to_datetime(f_['t1'].max(),unit='s')}")
print(f"грид интервал: {pd.to_datetime(g_['t0'].min(),unit='s')} .. {pd.to_datetime(g_['t1'].max(),unit='s')}")

# Пересечения по одному тикеру (конфликт на счёте)
o_same = overlaps(f_,g_,by_pair=True)
print(f"\n== Перекрытия по одному тикеру (фибо vs грид одновременно): {len(o_same)} пар сделок ==")
from collections import Counter
print("  по сторонам:", dict(Counter((a,b) for _,a,b in o_same)))

# Общее количество одновременных (все тикеры, любые пары -- сколько фибо сделок совпало с любой грид по времени)
o_any = 0
for _,r in f_.iterrows():
    m=g_[(g_['t0']<r['t1'])&(r['t0']<g_['t1'])]
    if len(m): o_any+=1
print(f"\nФибо-сделок, перекрывающихся с ХОТЯ БЫ ОДНОЙ грид-сделкой (любой тикер): {o_any} из {len(f_)}")

# Временнáя доля перекрытия открытости (min-интервалы)
f_open = f_['t1'].max()-f_['t0'].min(); g_open = g_['t1'].max()-g_['t0'].min()
tot = max(g_['t1'].max(),f_['t1'].max())-min(g_['t0'].min(),f_['t0'].min())
print(f"Совокупная длительность открытых фибо: {f_open/3600:.0f} ч, грид: {g_open/3600:.0f} ч, общий span {tot/3600:.0f} ч")

# Плотность одновременности: число тикеров времени, где обе открыты
tmin=min(f_['t0'].min(),g_['t0'].min()); tmax=max(f_['t1'].max(),g_['t1'].max())
gf=np.unique(np.concatenate([f_['t0'].values,f_['t1'].values]))
gg=np.unique(np.concatenate([g_['t0'].values,g_['t1'].values]))
gridt=np.unique(np.concatenate([gf,gg]))
gridt=gridt[(gridt>=tmin)&(gridt<=tmax)]
open_f=np.zeros(len(gridt),dtype=bool); open_g=np.zeros(len(gridt),dtype=bool)
for _,r in f_.iterrows():
    open_f[(gridt>=r['t0'])&(gridt<r['t1'])]=True
for _,r in g_.iterrows():
    open_g[(gridt>=r['t0'])&(gridt<r['t1'])]=True
both=np.logical_and(open_f,open_g)
print(f"\nДоля времени, когда обе стратегии держат позиции одновременно: {both.mean()*100:.1f}%")
print(f"фибо одна открыта: {100*(open_f&~open_g).mean():.1f}%, грид одна: {100*(open_g&~open_f).mean():.1f}%, ни одна: {100*(~open_f&~open_g).mean():.1f}%")
