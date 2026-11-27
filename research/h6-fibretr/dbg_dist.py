import sys; sys.path.insert(0,'/home/user/projects/tqa-f')
import numpy as np
from strategies.trend_sma.data_provider import load_ticker_bars
from strategies.fibretr.detect import detect
from tqa_f.data.forex_specs import SPECS, QUOTE_MAP
PIP={'xauusd':0.01}
def ps(p): return PIP.get(p,0.0001)
def pip_cost_usd(pair, prc):
    spec=SPECS[pair]; contract=spec[0]; pip=ps(pair); quote=QUOTE_MAP.get(pair,'USD')
    cvt=1.0
    if quote!='USD': cvt=prc if pair[3:]=='USD' else (1.0/prc if prc>0 else np.nan)
    return contract*pip*cvt
def tstat(v):
    v=np.array(v,dtype=float); v=v[np.isfinite(v)]
    if len(v)<2: return 0
    m,sd=np.mean(v),np.std(v,ddof=1)
    return m/(sd/np.sqrt(len(v))) if sd>0 else 0
pair='xauusd'
b=load_ticker_bars(pair,'2019-01-01','2026-12-31')
e=detect(b,{'X':70,'entry':'both','L':5,'rat':4.0,'atr_n':14})
ts=np.array([int(x['ts'].timestamp()) for x in b],dtype='int64')
hi=np.array([x['hi'] for x in b],dtype='float64'); lo=np.array([x['lo'] for x in b],dtype='float64')
cl=np.array([x['prc'] for x in b],dtype='float64')
prev=np.concatenate([[cl[0]],cl[:-1]]); tr=np.maximum(hi-lo,np.maximum(np.abs(hi-prev),np.abs(lo-prev)))
atr=np.convolve(tr,np.ones(14)/14,mode='same')
comm=35.0; p=ps(pair)
base=[]; trail=[]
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
    rng=hh-ll; lvl=hh-0.7*rng if ddir==1 else ll+0.7*rng
    if ddir==1:
        lp=int(np.searchsorted(-rmin,-lvl,side='left')); lim=lp<len(rmin) and rmin[lp]<=lvl
        bp=int(np.searchsorted(rmax,hh,side='right')); bo=bp<len(rmax) and rmax[bp]>hh
    else:
        lp=int(np.searchsorted(rmax,lvl,side='left')); lim=lp<len(rmax) and rmax[lp]>=lvl
        bp=int(np.searchsorted(-rmin,-ll,side='right')); bo=bp<len(rmin) and rmin[bp]<ll
    if not(lim or bo): continue
    pos=lp if lim else bp; epx=lvl if lim else (hh if ddir==1 else ll)
    cost=pip_cost_usd(pair,epx); atr0=float(atr[t])
    base.append((((cl[end_idx]-epx)*ddir/p-comm))*cost)
    seg_lo=lo[pos+1:end_idx+1]
    if ddir==1:
        runmax=np.maximum.accumulate(hi[pos+1:end_idx+1])
        act=runmax-epx>=1.0*atr0; hit=act&(seg_lo<=runmax-2.0*atr0)
        px=float(runmax[int(np.argmax(hit))]-2.0*atr0) if hit.any() else cl[end_idx]
    else:
        runmin=np.minimum.accumulate(lo[pos+1:end_idx+1])
        act=epx-runmin>=1.0*atr0; hit=act&(hi[pos+1:end_idx+1]>=runmin+2.0*atr0)
        px=float(runmin[int(np.argmax(hit))]+2.0*atr0) if hit.any() else cl[end_idx]
    trail.append(((px-epx)*ddir/p-comm)*cost)
base=np.array(base); trail=np.array(trail)
print(f'xau n={len(base)}')
print(f'BASE:  mean={base.mean():.1f} median={np.median(base):.1f} p99={np.percentile(base,99):.0f} max={base.max():.0f}')
print(f'TRAIL: mean={trail.mean():.1f} median={np.median(trail):.1f} p99={np.percentile(trail,99):.0f} max={trail.max():.0f} wr={(trail>0).mean():.3f}')
print(f't(head): {tstat(trail):.1f}')
# доля сделок где трейл сработал (px!=cl[end])
n_hit=sum(1 for ev in e[:0] if False)
# посчитаем сколько трейл-выходов не равно концу
