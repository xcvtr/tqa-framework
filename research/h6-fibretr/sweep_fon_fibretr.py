#!/usr/bin/env python3
"""Свип параметров грида-на-фибретровских-импульсах (M1).
Прогон по всем конфигурациям, результат на диск CSV. Без ускорителей кэша."""
import sys, os, time, json
import numpy as np
from datetime import datetime, timezone
sys.path.insert(0, '/home/user/projects/tqa-f')
from strategies.fibretr.detect import detect, session_end, _to_dt, DEFAULT_PARAMS
from strategies.trend_sma.data_provider import load_ticker_bars

YEAR = int(os.environ.get('PRES_YEAR','2026'))
PAIRS = os.environ.get('PRES_PAIRS','eurusd,gbpusd').split(',')
GRID_SWEEP = json.loads(os.environ.get('GRID_SWEEP',
  '{"rat":[4,6,8,10],"rr":[0.10,0.20,0.382,0.50],"sa":[0.5,1.0,2.0,3.0],"dep":[0.20,0.382,0.50]}'))

def ts_i(b):
    return int(_to_dt(b['ts']).replace(tzinfo=timezone.utc).timestamp())

def get_spr(p, cl):
    from tqa_f.data.forex_specs import SPECS as SC
    spec = json.load(open('/home/user/projects/tqa-f/research/h6-fibretr/alfaspecs/ALFA_parsed.json'))
    pt = SC.get(p); point = pt[2] if pt else None
    sp = spec.get(p,{})
    if sp.get('spread_pct'): return float(sp['spread_pct'])
    if sp.get('spread_pts') and point: return float(sp['spread_pts']*point)/max(float(np.median(cl)),1e-9)*100
    return 0.0

def precompute(p, bars):
    n = len(bars)
    hi = np.array([b['hi'] for b in bars],float); lo = np.array([b['lo'] for b in bars],float)
    cl = np.array([b['prc'] for b in bars],float)
    tr = np.empty(n); tr[0]=hi[0]-lo[0]
    tr[1:] = np.maximum(hi[1:]-lo[1:], np.maximum(np.abs(hi[1:]-cl[:-1]), np.abs(lo[1:]-cl[:-1])))
    atr = np.full(n, np.nan)
    A = 14
    if n>=A:
        cs = np.cumsum(tr); atr[A-1]=cs[A-1]/A; atr[A:]=(cs[A:]-cs[:-A])/A
    ts_int = np.array([ts_i(b) for b in bars], dtype='int64')
    return hi, lo, cl, atr, ts_int

def run_manual(p, bars, rat, rr, sa, dep, win=480, wout=480):
    cfg = {**DEFAULT_PARAMS,'rat':rat,'atr_n':14,'entry':'both'}
    evs = detect(bars, cfg)
    if not evs: return []
    hi,lo,cl,atr,ts_int = precompute(p,bars); m=len(bars)
    spr = get_spr(p, cl)
    out=[]
    for ev in evs:
        t = int(ev['idx_impulse'])
        if t>=m-1: continue
        hh=float(ev['hh']); ll=float(ev['ll']); move=hh-ll
        if move<=0: continue
        end_dt = session_end(bars[t].get('ts'))
        if end_dt is None: continue
        end_pos = int(np.searchsorted(ts_int, int(end_dt.replace(tzinfo=timezone.utc).timestamp()), side='left'))-1
        if end_pos<=t: continue
        side = 1 if ev['direction']=='LONG' else -1
        a_t = atr[t] if np.isfinite(atr[t]) and atr[t]>0 else (hh-ll)/max(rat,1e-9)
        if side==1:
            lev=hh-rr*move; j0=None
            for j in range(t+1,min(t+1+win,m)):
                if lo[j]<=lev: j0=j;break
            if j0 is None: continue
            entry=lev; a_ent=atr[j0] if np.isfinite(atr[j0]) and atr[j0]>0 else a_t
            stop=entry+sa*a_ent; tp=entry-dep*move; ex=None; rsn=None
            for j in range(j0+1,min(j0+1+wout,m)):
                if lo[j]<=tp: ex=tp;rsn='take';break
                if hi[j]>=stop: ex=stop;rsn='stop';break
            if ex is None:
                k=min(j0+wout,m-1,end_pos)
                if k<=j0: continue
                ex=cl[k];rsn='tail'
            out.append(((entry-ex)/entry*100.0-spr, rsn))
        else:
            lev=ll+rr*move; j0=None
            for j in range(t+1,min(t+1+win,m)):
                if hi[j]>=lev: j0=j;break
            if j0 is None: continue
            entry=lev; a_ent=atr[j0] if np.isfinite(atr[j0]) and atr[j0]>0 else a_t
            stop=entry-sa*a_ent; tp=entry+dep*move; ex=None; rsn=None
            for j in range(j0+1,min(j0+1+wout,m)):
                if hi[j]>=tp: ex=tp;rsn='take';break
                if lo[j]<=stop: ex=stop;rsn='stop';break
            if ex is None:
                k=min(j0+wout,m-1,end_pos)
                if k<=j0: continue
                ex=cl[k];rsn='tail'
            out.append(((ex-entry)/entry*100.0-spr, rsn))
    return out

def main():
    S = GRID_SWEEP
    allrows=[]
    for p in PAIRS:
        bars_raw = load_ticker_bars(p, f'{YEAR}-01-01', f'{YEAR+1}-01-01')
        bars = [{'ts':b['ts'] if isinstance(b['ts'],datetime) else _to_dt(b['ts']),
                 'opn':float(b['opn']),'hi':float(b['hi']),'lo':float(b['lo']),'prc':float(b['prc'])}
                for b in bars_raw if _to_dt(b['ts']).year==YEAR]
        print(f'[{p}] {len(bars)} bars', flush=True)
        if not bars: continue
        for rat in S['rat']:
            for rr in S['rr']:
                for sa in S['sa']:
                    for dep in S['dep']:
                        t0=time.time()
                        t=run_manual(p,bars,rat,rr,sa,dep)
                        if len(t)<30:
                            continue
                        a=np.array([x[0] for x in t]); rsn=[x[1] for x in t]
                        allrows.append([p,rat,rr,sa,dep,len(t),round(float(a.mean()),5),
                                        round(100*np.mean(a>0),1),
                                        round(100*np.mean([r=='stop' for r in rsn]),1),
                                        round(100*np.mean([r=='take' for r in rsn]),1),
                                        round(time.time()-t0,1)])
    out = f'{YEAR}_grid_on_fibretr_sweep.csv'
    import csv
    with open(out,'w',newline='') as f:
        w=csv.writer(f); w.writerow(['pair','rat','rr','sa','dep','n','mean_net_pct','wr_pct','stop_pct','take_pct','sec'])
        w.writerows(allrows)
    print(f'saved {out}: {len(allrows)} cfgs', flush=True)

if __name__=='__main__':
    main()
