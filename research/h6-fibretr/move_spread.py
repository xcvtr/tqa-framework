import json,numpy as np,sys,os
sys.path.insert(0,'/home/user/projects/tqa-f')
from strategies.trend_sma.data_provider import load_ticker_bars
from strategies.fibretr.detect import detect, atr_series
from tqa_f.data.forex_specs import SPECS as SC
base="/home/user/projects/tqa-f/research/h6-fibretr"
specs=json.load(open(f"{base}/alfaspecs/ALFA_parsed.json"))
price={'eurusd':1.08,'gbpusd':1.27,'usdjpy':152,'audusd':0.66,'eurchf':0.94,
       'sber':300,'lkoh':250,'tsla':180,'xauusd':2400,'btcusd':41000}
def bp_of(tk,spec):
    if spec['spread_pct'] is not None: return float(spec['spread_pct'])*100
    p=spec['point']
    if p is None and tk in SC: p=float(SC[tk][1])
    if not p: return None
    return spec['spread_pts']*p/price.get(tk,1.0)*1e4
def work(tk):
    bars=load_ticker_bars(tk,'2019-01-01','2026-12-31')
    if not bars: return dict(error="no bars")
    # урезаем: только первые ~150k баров (экономия). если барло больше - берём макс 150k
    bars=bars[:150000]
    cl=np.array([b['prc'] for b in bars],dtype=float)
    med=float(np.median(cl))
    try:
        evs=detect(bars,{'X':70,'entry':'both','L':5,'rat':4.0,'atr_n':14})
        atr=atr_series(bars,14)
    except Exception as ex:
        return dict(error=f"detect fail {ex}")
    moves=[]
    for e in evs[:200]:
        t=e['idx_impulse']
        if not(0<=t<len(atr)) or not np.isfinite(atr[t]) or atr[t]<=0: continue
        rng=e['hh']-e['ll']
        if rng<=0 or not np.isfinite(rng): continue
        moves.append(0.3*rng/med*1e4)
    if not moves: return dict(error="no moves", n_ev=len(evs))
    sp=bp_of(tk,specs[tk])
    mv=float(np.median(moves))
    return dict(spread_bp=sp, move_bp=mv, ratio=mv/sp if sp else None, n=len(moves))
out={}
for k in ['eurusd','gbpusd','usdjpy','audusd','sber','lkoh','tsla','xauusd','btcusd']:
    print("start",k,flush=True)
    out[k]=work(k)
    print("done",k,out[k],flush=True)
json.dump(out,open(base+"/out_move_spread.json","w"),indent=1)
print("SAVED")
