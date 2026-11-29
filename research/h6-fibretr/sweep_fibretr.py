#!/usr/bin/env python3
"""Свип параметров входа fibretr-M15 (X, rat, L [+ atr_n]) по всем тикерам 2026.
Каузальный backtest (вход только с t+1, как в fibretr_backtest_m15).
Метрики: n, mean net_pips, WR, t-stats по (pair,block10), % кросс-позитивных пар.
Загружаем M1 один раз, ресемплим в 15m, гоним detect() по сетке.
"""
import sys, json, itertools
sys.path.insert(0, '/home/user/projects/tqa-f')
import numpy as np, pandas as pd
from strategies.trend_sma.data_provider import load_ticker_bars
from strategies.fibretr.detect import detect

TICKERS='eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audcad,audnzd,audjpy,gbpnzd,audchf,euraud,chfjpy,eurgbp,eurchf,eurjpy,eurnzd,eurcad,eurnok,gbpaud,gbpcad,gbpchf,gbpjpy,usdnok,usdzar,usdrub,eurrub,usdmxn,usddkk,eurdkk,usdsek,eursek,cnyrub,tryrub,usdcny,eurcny,usdtry,eurtry,usdsgd,usdils'.split(',')
PIP={'usdjpy':0.01,'audjpy':0.01,'gbpjpy':0.01,'eurjpy':0.01,'xauusd':0.01}
COM={'eurusd':1.0,'gbpusd':1.0,'usdchf':1.0,'usdcad':1.0,'audusd':1.0,'usdjpy':0.6,'audjpy':2.0,'gbpjpy':2.0,'eurjpy':2.0,'eurgbp':2.0,'euraud':2.0,'nzdusd':2.0,'xauusd':35.0}
def ps(p): return PIP.get(p,0.0001)
def cm(p): return COM.get(p,1.0)

def resample(bars):
    df=pd.DataFrame([{'ts':b['ts'],'o':b['opn'],'h':b['hi'],'l':b['lo'],'c':b['prc']} for b in bars]).set_index('ts')
    out=pd.DataFrame({'o':df['o'].resample('15min').first().dropna(),
                      'h':df['h'].resample('15min').max().dropna(),
                      'l':df['l'].resample('15min').min().dropna(),
                      'c':df['c'].resample('15min').last().dropna()}).dropna()
    return [{'ts':ts,'opn':float(o),'hi':float(h),'lo':float(l),'prc':float(c)} for ts,o,h,l,c in zip(out.index,out['o'],out['h'],out['l'],out['c'])]

def tstat(v):
    v=np.asarray(v,float); v=v[~np.isnan(v)]; n=len(v)
    if n<2: return 0.0
    sd=float(np.std(v,ddof=1))
    return 0.0 if sd<=0 else float(np.mean(v))/(sd/np.sqrt(n))

def run_pair(pair,bars,X,entry,L,rat,atr_n):
    ev=detect(bars,{'X':X,'entry':entry,'L':L,'rat':rat,'atr_n':atr_n})
    if not ev: return []
    ts=np.array([int(b['ts'].timestamp()) for b in bars],dtype='int64')
    hi=np.array([b['hi'] for b in bars]); lo=np.array([b['lo'] for b in bars])
    cl=np.array([b['prc'] for b in bars]); op=np.array([b['opn'] for b in bars])
    out=[]
    for e in ev:
        t=int(e['idx_impulse'])
        if t<0 or t>=len(cl)-1: continue
        ddir=1 if e['direction']=='LONG' else -1
        hh,ll=float(e['hh']),float(e['ll'])
        end_ep=int(e['sess_end_ts'].replace(tzinfo=__import__('datetime').timezone.utc).timestamp())
        ei=int(np.searchsorted(ts,end_ep,side='left'))-1
        if ei<=t: continue
        w=slice(t+1,ei+1)
        rmin=np.minimum.accumulate(lo[w]); rmax=np.maximum.accumulate(hi[w])
        exit_px=cl[ei]; f=X/100.0; rng=hh-ll
        lvl=hh-f*rng if ddir==1 else ll+f*rng
        filled=False; epx=np.nan
        lim_pos=int(np.searchsorted(-rmin,-lvl,side='left')); lim_ok=lim_pos<len(rmin) and rmin[lim_pos]<=lvl
        bo_pos=int(np.searchsorted(rmax,hh,side='right')); bo_ok=bo_pos<len(rmax) and rmax[bo_pos]>hh
        if not ddir==1:
            lim_pos=int(np.searchsorted(rmax,lvl,side='left')); lim_ok=lim_pos<len(rmax) and rmax[lim_pos]>=lvl
            bo_pos=int(np.searchsorted(-rmin,-ll,side='right')); bo_ok=bo_pos<len(rmin) and rmin[bo_pos]<ll
        if entry in('limit','both') and lim_ok: filled=True; epx=lvl
        elif entry in('breakout','both') and bo_ok: filled=True; epx=hh if ddir==1 else ll
        if not filled: continue
        gross=(exit_px-epx)*ddir/ps(pair)-cm(pair)
        blk=int(ts[t]//86400//10); yr=int(e['sess_end_ts'].year)
        out.append((pair,yr,blk,gross))
    return out

def main():
    Xs=[int(x) for x in sys.argv[1].split(',')] if len(sys.argv)>1 else [30,38,50,70]
    RATS=[float(x) for x in sys.argv[2].split(',')] if len(sys.argv)>2 else [3.0,4.0,5.0]
    ATRN=[int(x) for x in sys.argv[3].split(',')] if len(sys.argv)>3 else [14]
    ENTRY='both'; LS=[5]
    data={}
    for tk in TICKERS:
        try: bars=load_ticker_bars(tk,'2026-01-01','2026-12-31')
        except Exception: continue
        data[tk]=resample(bars)
        print(f'cached {tk} {len(data[tk])} bars15',flush=True)
    results=[]
    for X,rat,an in itertools.product(Xs,RATS,ATRN):
        rows=[]
        for tk,b in data.items():
            rows+=run_pair(tk,b,X,ENTRY,5,rat,an)
        if not rows: continue
        df=pd.DataFrame(rows,columns=['pair','yr','blk','net'])
        n=len(df); mean=df.net.mean(); wr=100*(df.net>0).mean()
        agg=df.groupby(['pair','blk']).net.sum()
        t=tstat(agg.values)
        cross=100*(df.groupby('pair').net.mean()>0).mean()
        print(f'X={X:3d} rat={rat} atr_n={an}: n={n:5d} mean={mean:+.4f} WR={wr:4.0f}% t={t:+5.2f} cross%={cross:4.0f}%',flush=True)
        results.append((X,rat,an,n,mean,wr,t,cross))
    json.dump(results,open('/home/user/projects/tqa-f/research/h6-fibretr/sweep_fibretr_X.json','w'))
    print('DONE')

if __name__=='__main__':
    main()
