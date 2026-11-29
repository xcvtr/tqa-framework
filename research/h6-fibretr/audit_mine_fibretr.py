#!/usr/bin/env python3
"""Fibretr honest-check: gap-through у лимитки и каузальность окна.
Лимитка LONG=lvl ниже hh: fill если lo<=lvl. Для BUY-limit gap вниз НЕ завышает
(покупатель наполнится через гэп только хуже/лучше по цене, но сделка реальна
если цена УЖЕ ниже уровня? НЕ верно для limit: лимитка ставится на коррекцию X%,
исполняется при касании СВЕРХУ ВНИЗ. Если бар открылся гэпом ДАЛЕКО ниже lvl (весь
бар ниже), реально лимитка НЕ исполнилась бы по lvl — рынок ушёл ниже, лимитка
осталась не сработавшей (или исполнилась по следующей лучшей). Пров��рим, сколько
fill имеют бар целиком ниже/выше уровня и как меняются метрики если требовать касание.
"""
import sys, numpy as np, pandas as pd
sys.path.insert(0,'/home/user/projects/tqa-f')
from strategies.trend_sma.data_provider import load_ticker_bars
from strategies.fibretr.detect import detect
from scripts.fibretr_backtest_m15 import resample_m1_to_tf, pip_size, COMMISSION

pairs=['eurusd','gbpusd','usdjpy']; X=70; ENTRY='both'; L=5; RAT=4.0
def resample_here(bars):
    df=pd.DataFrame([{'ts':b['ts'],'o':b['opn'],'h':b['hi'],'l':b['lo'],'c':b['prc']} for b in bars]).set_index('ts')
    o=df['o'].resample('15min').first().dropna(); h=df['h'].resample('15min').max().dropna()
    l=df['l'].resample('15min').min().dropna(); c=df['c'].resample('15min').last().dropna()
    return pd.DataFrame({'o':o,'h':h,'l':l,'c':c}).dropna()

for pair in pairs:
    bars=load_ticker_bars(pair,'2026-01-01','2026-12-31')
    df=resample_here(bars)
    h=df['h'].values;l=df['l'].values;c=df['c'].values
    ts=df.index
    bars15=[{'ts':t,'opn':float(o),'hi':float(a),'lo':float(b),'prc':float(cc)} for t,o,a,b,cc in zip(df.index,df['o'],h,l,c)]
    events=detect(bars15,{'X':X,'entry':ENTRY,'L':L,'rat':RAT,'atr_n':14})
    gap_lim=0; total_lim=0
    for e in events:
        t=int(e['idx_impulse']); ddir=1 if e['direction']=='LONG' else -1
        hh,ll=e['hh'],e['ll']; f=X/100.0; rng=hh-ll
        lvl=hh-f*rng if ddir==1 else ll+f*rng
        # окно входа t+1..конец сессии по коду backtest_m15
        end_dt=e['sess_end_ts'].replace(tzinfo=__import__('datetime').timezone.utc)
        end_ep=int(end_dt.timestamp()); tss=np.array([int(x.timestamp()) for x in ts],dtype='int64')
        end_idx=int(np.searchsorted(tss,end_ep,side='left'))-1
        if end_idx<=t: continue
        w=slice(t+1,end_idx+1)
        rmin=np.minimum.accumulate(l[w]); rmax=np.maximum.accumulate(h[w])
        if ddir==1:
            lim_pos=int(np.searchsorted(-rmin,-lvl,side='left'))
            lim_ok=lim_pos<len(rmin) and rmin[lim_pos]<=lvl
            if lim_ok:
                total_lim+=1; j=t+1+lim_pos
                # бар целиком выше lvl (не было касания снизу для лимитки? для buy-лимитки надо low<=lvl уже есть)
                # gap-завышение для BUY-limit: рынок открылся гэпом вниз ПОД lvl и весь бар ниже -> limit не сработал на lvl
                if h[j]<lvl:
                    gap_lim+=1  # весь бар ниже lvl
        else:
            lim_pos=int(np.searchsorted(rmax,lvl,side='left'))
            lim_ok=lim_pos<len(rmax) and rmax[lim_pos]>=lvl
            if lim_ok:
                total_lim+=1; j=t+1+lim_pos
                if l[j]>lvl:  # весь бар выше lvl для SELL-limit
                    gap_lim+=1
    print(f'{pair}: fibretr limit fills total={total_lim} gap-through(весь бар за уровнем)={gap_lim} ({100*gap_lim/max(total_lim,1):.1f}%)')
