#!/usr/bin/env python3
"""Свип параметров грида-на-фибретровских-импульсах (M1), БЫСТРЫЙ.
detect() зависит только от rat -> кэшируем события на (pair, rat), затем
переиспользуем для всех (rr,sa,dep). Вместо 192 детектов на пару -> 4."""
import sys, os, time, json
import numpy as np
from datetime import datetime, timezone
sys.path.insert(0, '/home/user/projects/tqa-f')
from strategies.fibretr.detect import detect, session_end, _to_dt, DEFAULT_PARAMS
from strategies.trend_sma.data_provider import load_ticker_bars

YEAR = int(os.environ.get('PRES_YEAR','2026'))
FROM_ = os.environ.get('PRES_FROM') or f'{YEAR}-01-01'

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

class Cache:
    def __init__(self, p):
        bars_raw = load_ticker_bars(p, f'{YEAR}-01-01', f'{YEAR+1}-01-01')
        self.bars = [{'ts':b['ts'] if isinstance(b['ts'],datetime) else _to_dt(b['ts']),
                      'opn':float(b['opn']),'hi':float(b['hi']),'lo':float(b['lo']),'prc':float(b['prc'])}
                     for b in bars_raw if _to_dt(b['ts']).year==YEAR
                     and _to_dt(b['ts'])>=datetime.fromisoformat(FROM_)]
        if not self.bars: raise ValueError('no data')
        self.p=p
        n=len(self.bars)
        self.hi=np.array([b['hi'] for b in self.bars]); self.lo=np.array([b['lo'] for b in self.bars])
        self.cl=np.array([b['prc'] for b in self.bars])
        tr=np.empty(n); tr[0]=self.hi[0]-self.lo[0]
        tr[1:]=np.maximum(self.hi[1:]-self.lo[1:],np.maximum(np.abs(self.hi[1:]-self.cl[:-1]),np.abs(self.lo[1:]-self.cl[:-1])))
        self.atr=np.full(n,np.nan); A=14
        if n>=A:
            cs=np.cumsum(tr); self.atr[A-1]=cs[A-1]/A; self.atr[A:]=(cs[A:]-cs[:-A])/A
        self.ts_int=np.array([ts_i(b) for b in self.bars],dtype='int64')
        self.spr=get_spr(p,self.cl)
        self.ev_by_rat={}

    def events(self, rat):
        if rat in self.ev_by_rat: return self.ev_by_rat[rat]
        cfg={**DEFAULT_PARAMS,'rat':rat,'atr_n':14,'entry':'both'}
        evs=detect(self.bars,cfg)
        evs2=[]
        for ev in evs:
            t=int(ev['idx_impulse'])
            if t>=len(self.bars)-1: continue
            hh=float(ev['hh']);ll=float(ev['ll'])
            if hh-ll<=0: continue
            evs2.append((t,ev['direction'],hh,ll))
        self.ev_by_rat[rat]=evs2
        return evs2

    def session_end_pos(self, t):
        end_dt=session_end(self.bars[t].get('ts'))
        if end_dt is None: return None
        ep=int(np.searchsorted(self.ts_int,int(end_dt.replace(tzinfo=timezone.utc).timestamp()),side='left'))-1
        return ep if ep>t else None

def simulate(C, rat, rr, sa, dep, win=480, wout=480):
    m=len(C.bars); hi,lo,cl,atr,spr=C.hi,C.lo,C.cl,C.atr,C.spr
    out=[]
    for (t,d,hh,ll) in C.events(rat):
        move=hh-ll
        a_t=atr[t] if np.isfinite(atr[t]) and atr[t]>0 else move/max(rat,1e-9)
        side=1 if d=='LONG' else -1
        if side==1:
            lev=hh-rr*move; j0=None
            for j in range(t+1,min(t+1+win,m)):
                if lo[j]<=lev: j0=j;break
            if j0 is None: continue
            entry=lev; a_ent=atr[j0] if np.isfinite(atr[j0]) and atr[j0]>0 else a_t
            stop=entry+sa*a_ent; tp=entry-dep*move; ex=None;rsn=None
            for j in range(j0+1,min(j0+1+wout,m)):
                if lo[j]<=tp: ex=tp;rsn='take';break
                if hi[j]>=stop: ex=stop;rsn='stop';break
            if ex is None:
                ep=C.session_end_pos(j0)
                k=min(j0+wout,m-1) if ep is None else min(j0+wout,m-1,ep)
                if k<=j0: continue
                ex=cl[k];rsn='tail'
            out.append((((entry-ex)/entry*100.0)-spr, rsn))
        else:
            lev=ll+rr*move; j0=None
            for j in range(t+1,min(t+1+win,m)):
                if hi[j]>=lev: j0=j;break
            if j0 is None: continue
            entry=lev; a_ent=atr[j0] if np.isfinite(atr[j0]) and atr[j0]>0 else a_t
            stop=entry-sa*a_ent; tp=entry+dep*move; ex=None;rsn=None
            for j in range(j0+1,min(j0+1+wout,m)):
                if hi[j]>=tp: ex=tp;rsn='take';break
                if lo[j]<=stop: ex=stop;rsn='stop';break
            if ex is None:
                ep=C.session_end_pos(j0)
                k=min(j0+wout,m-1) if ep is None else min(j0+wout,m-1,ep)
                if k<=j0: continue
                ex=cl[k];rsn='tail'
            out.append((((ex-entry)/entry*100.0)-spr, rsn))
    return out

def main():
    pairs=os.environ.get('PRES_PAIRS','eurusd').split(',')
    rats=[4.0,6.0,8.0,10.0]
    rrs=[0.10,0.20,0.382,0.50]
    sas=[0.5,1.0,2.0,3.0]
    deps=[0.20,0.382,0.50]
    rows=[]
    for p in pairs:
        t0=time.time()
        try: C=Cache(p)
        except Exception as e: print('skip',p,e,flush=True); continue
        print(f'[{p}] {len(C.bars)} bars',flush=True)
        for rat in rats:
            evs=C.events(rat)
            for rr in rrs:
                for sa in sas:
                    for dep in deps:
                        t=simulate(C,rat,rr,sa,dep)
                        if len(t)<30: continue
                        a=np.array([x[0] for x in t]); rsn=[x[1] for x in t]
                        rows.append([p,rat,rr,sa,dep,len(t),round(float(a.mean()),5),
                                     round(100*np.mean(a>0),1),
                                     round(100*np.mean([r=='stop' for r in rsn]),1),
                                     round(100*np.mean([r=='take' for r in rsn]),1)])
        print(f'  [{p}] done {time.time()-t0:.0f}s',flush=True)
    out=f'{YEAR}_grid_on_fibretr_sweep.csv'
    import csv
    with open(out,'w',newline='') as f:
        w=csv.writer(f); w.writerow(['pair','rat','rr','sa','dep','n','mean_net_pct','wr_pct','stop_pct','take_pct'])
        w.writerows(rows)
    print(f'saved {out}: {len(rows)} cfgs',flush=True)

if __name__=='__main__':
    main()
