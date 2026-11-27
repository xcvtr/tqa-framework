import sys; sys.path.insert(0,'/home/user/projects/tqa-f')
import numpy as np
from strategies.trend_sma.data_provider import load_ticker_bars
from strategies.fibretr.detect import detect
from tqa_f.data.forex_specs import SPECS, QUOTE_MAP
PIP={'usdjpy':0.01,'audjpy':0.01,'gbpjpy':0.01,'eurjpy':0.01,'xauusd':0.01}
def ps(p): return PIP.get(p,0.0001)
COMM={'eurusd':1.0,'gbpusd':1.0,'usdchf':1.0,'usdcad':1.0,'audusd':1.0,'usdjpy':0.6,'audjpy':2.0,'gbpjpy':2.0,'eurjpy':2.0,'eurgbp':2.0,'euraud':2.0,'nzdusd':2.0,'xauusd':35.0}
def pip_cost_usd(pair, prc):
    spec=SPECS[pair]; contract=spec[0]; pip=ps(pair)
    quote=QUOTE_MAP.get(pair,'USD')
    cvt=1.0
    if quote!='USD': cvt = prc if pair[3:]=='USD' else (1.0/prc if prc>0 else np.nan)
    return contract*pip*cvt
pair='eurusd'
b=load_ticker_bars(pair,'2019-01-01','2026-12-31')
e=detect(b,{'X':70,'entry':'both','L':5,'rat':4.0,'atr_n':14})
ts=np.array([int(x['ts'].timestamp()) for x in b],dtype='int64')
hi=np.array([x['hi'] for x in b],dtype='float64'); lo=np.array([x['lo'] for x in b],dtype='float64')
cl=np.array([x['prc'] for x in b],dtype='float64'); op=np.array([x['opn'] for x in b],dtype='float64')
prev=np.concatenate([[cl[0]],cl[:-1]])
tr=np.maximum(hi-lo,np.maximum(np.abs(hi-prev),np.abs(lo-prev)))
atr=np.convolve(tr,np.ones(14)/14,mode='same')
p=ps(pair); comm=COMM[pair]
base=[]; trail=[]; samples=[]
for ev in e:
    t=int(ev['idx_impulse'])
    if t<0 or t>=len(cl)-1: continue
    ddir=1 if ev['direction']=='LONG' else -1
    hh,ll=float(ev['hh']),float(ev['ll'])
    if hh<=ll: continue
    end_ep=int(ev['sess_end_ts'].replace(tzinfo=__import__('datetime').timezone.utc).timestamp())
    end_idx=int(np.searchsorted(ts,end_ep,side='left'))-1
    if end_idx<=t: continue
    w=slice(t+1,end_idx+1); rmin=np.minimum.accumulate(lo[w]); rmax=np.maximum.accumulate(hi[w])
    f=0.7; rng=hh-ll; lvl=hh-f*rng if ddir==1 else ll+f*rng
    if ddir==1:
        lp=int(np.searchsorted(-rmin,-lvl,side='left')); lim=lp<len(rmin) and rmin[lp]<=lvl
        bp=int(np.searchsorted(rmax,hh,side='right')); bo=bp<len(rmax) and rmax[bp]>hh
    else:
        lp=int(np.searchsorted(rmax,lvl,side='left')); lim=lp<len(rmax) and rmax[lp]>=lvl
        bp=int(np.searchsorted(-rmin,-ll,side='right')); bo=bp<len(rmin) and rmin[bp]<ll
    if not (lim or bo): continue
    pos=lp if lim else bp; epx=lvl if lim else (hh if ddir==1 else ll)
    cost=pip_cost_usd(pair,epx); atr0=float(atr[t]) if np.isfinite(atr[t]) else float(atr[end_idx])
    if not np.isfinite(atr0) or atr0<=0: atr0=0.0001
    base.append(((cl[end_idx]-epx)*ddir/p-comm)*cost)
    seg_lo=lo[pos+1:end_idx+1]
    runmax=np.maximum.accumulate(hi[pos+1:end_idx+1])
    act=runmax-epx>=1.0*atr0
    hit=act&(seg_lo<=runmax-2.0*atr0)
    if hit.any():
        i=int(np.argmax(hit)); px=runmax[i]-2.0*atr0
    else:
        px=cl[end_idx]
    trail.append(((px-epx)*ddir/p-comm)*cost)
    if len(samples)<5 and hit.any():
        samples.append(dict(epx=epx,runmaxi=float(runmax[int(np.argmax(hit))]),atr0=atr0,px=px,ddir=ddir))
print('eurusd base mean=%.2f sum=%,.0f' % (np.mean(base),np.sum(base)))
print('eurusd trail mean=%.4f max=%.2f sum=%.0f' % (np.mean(trail),np.max(trail),np.sum(trail)))
for s in samples: print('sample',s)
print('n=',len(base))
