#!/usr/bin/env python3
"""Per-pair PnL грида-на-фибезотровских-импульсах (rat=8 rr=0.1 sa=3 dep=0.5).
По каждому year выводит по-парную sum_net% и WR. Для отбора чемпионов.
Честная логика из sweep_fon_fibretr_v2 (закрытие по take/stop/tail), спред вычтен."""
import sys, os, importlib
import numpy as np
sys.path.insert(0,'/home/user/projects/tqa-f')
sys.path.insert(0,'/home/user/projects/tqa-f/research/h6-fibretr')
import sweep_fon_fibretr_v2 as SW
importlib.reload(SW)

CONF=(8.0,0.1,3.0,0.5)

def per_pair(YR, pairs):
    os.environ['PRES_YEAR']=str(YR)
    importlib.reload(SW); from sweep_fon_fibretr_v2 import Cache, simulate
    out=[]
    for p in pairs:
        C=Cache(p)
        trades=simulate(C, CONF[0], CONF[1], CONF[2], CONF[3])
        n=len(trades); s=sum(x[0] for x in trades) if n else 0.0
        wr=100*np.mean([x[0]>0 for x in trades]) if n else float('nan')
        out.append((p,n,s,wr))
    return out

if __name__=='__main__':
    pairs=os.environ.get('PRES_PAIRS','eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audcad,audnzd,audjpy,gbpnzd,audchf,euraud,chfjpy,eurgbp,eurchf,eurjpy,eurnzd,eurcad,gbpaud,gbpcad,gbpchf,gbpjpy,usdsgd').split(',')
    yr=int(os.environ.get('PRES_YEAR','2026'))
    print(f'year={yr} conf={CONF}')
    print(f'{"pair":>8} {"n":>5} {"sum_net%":>10} {"WR%":>5}')
    tot=0.0; totn=0; pos=0
    for (p,n,s,wr) in per_pair(yr,pairs):
        tot+=s; totn+=n; pos+= (s>0)
        print(f'{p:>8} {n:5d} {s:+10.3f} {wr:4.0f}')
    print(f'TOTAL sum={tot:+.1f}% n={totn} pairs_in_plus={pos}/{len(pairs)}')
