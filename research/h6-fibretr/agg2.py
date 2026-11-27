#!/usr/bin/env python3
# H6-fibretr: агрегация + вердикт. Корректный M1-MTM MDD (vectorized).
import os, json
import numpy as np
import pandas as pd
from datetime import datetime, timezone
from scipy.stats import norm

SRC='/home/user/tmp/h4_impulse'
OUT='/home/user/tmp/h6_fibretr'

PIP={'usdjpy':0.01,'audjpy':0.01,'gbpjpy':0.01,'eurjpy':0.01,'xauusd':0.01}
def pip_size(p): return PIP.get(p,0.0001)
COMMISSION={'eurusd':1.0,'gbpusd':1.0,'usdchf':1.0,'usdcad':1.0,'audusd':1.0,'usdjpy':0.6,
 'audjpy':2.0,'gbpjpy':2.0,'eurjpy':2.0,'eurgbp':2.0,'euraud':2.0,'nzdusd':2.0,'xauusd':35.0}

trades=pd.read_parquet(f'{OUT}/trades.parquet')
baseline=pd.read_parquet(f'{OUT}/baseline_events.parquet')
CB=pd.read_csv(f'{OUT}/combos_all.csv')
pairs=sorted(trades.pair.unique())

pair_offset={}; total=0
caches={}; close_arrays={}
for pair in pairs:
    p=pd.read_parquet(f'{SRC}/data/{pair}.parquet')
    n=len(p); pair_offset[pair]=total; total+=n
    caches[pair]=p
    close_arrays[pair]=p.close.values.astype(np.float64)
off={p:pair_offset[p] for p in pairs}

def tstat(vals):
    vals=np.asarray(vals,dtype=float); vals=vals[~np.isnan(vals)]
    n=len(vals)
    if n<2: return 0.0
    m=float(np.mean(vals)); sd=float(np.std(vals,ddof=1))
    if sd<=0: return 0.0
    return m/(sd/np.sqrt(n))

def mdd_pair_global(pair, le, ex, ep, d, net):
    """M1-MTM MDD (pips): equity = realized_cum + unrealized(open); MDD=max peak-to-trough."""
    c=close_arrays[pair]; n=len(c); ps=pip_size(pair)
    if len(le)==0: return 0.0
    cnt=np.zeros(n+2); sumed=np.zeros(n+2); real=np.zeros(n+2)
    for i in range(len(le)):
        s=int(le[i]); e=int(ex[i])
        if e>n: e=n
        if s>=e:
            real[e]+=net[i]; continue
        cnt[s]+=1; cnt[e]-=1
        sumed[s]+=ep[i]*d[i]; sumed[e]-=ep[i]*d[i]
        real[e]+=net[i]
    cc=np.cumsum(cnt); ss=np.cumsum(sumed); rr=np.cumsum(real)
    nvalid=min(n, len(cc), len(ss))
    cc=cc[:nvalid]; ss=ss[:nvalid]; rr=rr[:nvalid]
    cvalid=close_arrays[pair][:nvalid]
    U=(cc*cvalid-ss)/ps
    equity=rr+U
    peak=np.maximum.accumulate(equity)
    return float((peak-equity).max()) if len(equity) else 0.0

def mdd_trades(sub,pair_key='pair'):
    details={}; overall=0.0
    for pair,g in sub.groupby(pair_key):
        b=off[pair]
        le=(g.g_entry.values-b).astype(np.int64)
        ex=(g.g_exit.values-b).astype(np.int64)
        ep=g.entry_px.values; d=g.dir.values; net=g.net_pips.values
        dd=mdd_pair_global(pair,le,ex,ep,d,net)
        details[pair]=dd; overall=max(overall,dd)
    return overall,details

def agg(sub_trades, base_ref):
    n=len(sub_trades)
    if n==0: return None
    mean=float(sub_trades.net_pips.mean()); wr=float((sub_trades.net_pips>0).mean())
    pm=sub_trades.groupby('pair').net_pips.mean(); cross=int((pm>0).sum())
    cl=sub_trades.groupby(['pair','block10']).net_pips.sum()
    t=tstat(cl.values)
    net_pct=(mean-base_ref)/abs(base_ref)*100
    return dict(n=n, mean=mean, wr=wr, cross=cross, t=t, net_pct=net_pct)

base_mean=float(baseline.base_net_pips.mean())
base_stats=dict(n=len(baseline), mean=base_mean,
                wr=float((baseline.base_net_pips>0).mean()),
                t=tstat(baseline.groupby(['pair','block10']).base_net_pips.sum().values),
                cross=int((baseline.groupby('pair').base_net_pips.mean()>0).sum()),
                n_pos=int((baseline.base_net_pips>0).sum()))
tcrit=float(norm.ppf(1-0.05/(2*len(CB))))
print('base(events) mean=%.3f t=%.2f WR=%.3f cross=%d combos=%d tcrit=%.3f' % (base_mean,base_stats['t'],base_stats['wr'],base_stats['cross'],len(CB),tcrit), flush=True)

SESS_END={0:8,1:13,2:22}; CUTOVER=np.datetime64(datetime(2026,8,10,tzinfo=timezone.utc))
de=pd.read_pickle(f'{SRC}/top_impulses_5atr.pkl')
EV=pd.DataFrame(de, columns=['pair','day','sess','move','atr','idx','L','dir','hh','ll'])
base_mdd_det={}
for pair in pairs:
    p=caches[pair]; ts=p.ts.values.astype(np.int64); o=p.open.values.astype(np.float64); c=p.close.values.astype(np.float64)
    tts=ts+np.where(pd.to_datetime(ts,unit='s',utc=True).values<CUTOVER,7200,0)
    hour=(tts//3600)%24; sess=np.where(hour<8,0,np.where(hour<13,1,np.where(hour<22,2,-1)))
    ev=EV[EV.pair==pair]
    les=[]; exs=[]; eps=[]; ds=[]; nets=[]
    for r in ev.itertuples():
        idx=int(r.idx); ddir=int(r.dir)
        if ddir not in (1,-1) or idx<0 or idx>=len(c)-1: continue
        esess=int(sess[idx])
        if esess not in SESS_END: continue
        ed=datetime.utcfromtimestamp(int(tts[idx]))
        boundary=datetime(ed.year,ed.month,ed.day,SESS_END[esess],tzinfo=timezone.utc).timestamp()
        se=int(np.searchsorted(tts,boundary))-1
        if se<=idx: continue
        les.append(idx+1); exs.append(se); eps.append(o[idx+1]); ds.append(ddir)
        nets.append((c[se]-o[idx+1])*ddir/pip_size(pair)-COMMISSION[pair])
    base_mdd_det[pair]=mdd_pair_global(pair,np.array(les),np.array(exs),np.array(eps),np.array(ds),np.array(nets))
base_mdd=float(max(base_mdd_det.values()))
print('base MDD(pips)=%.0f'%base_mdd, flush=True)

anchor_rows=[]
cand=CB[(CB.oos_n>=30)&(CB.oos_mean>0)&(CB.train_mean>0)].sort_values('oos_net_pct', ascending=False)
print('candidates:', len(cand), flush=True)
for _,r in cand.head(6).iterrows():
    em=(trades.L==r.L)&(trades.rat>=r.ATR)&(trades.X==r.X)&(trades.entry==r.entry)
    st=trades[em]
    s_tr=agg(st[st.year<=2023], base_mean)
    s_os=agg(st[st.year>2023], base_mean)
    s_all=agg(st, base_mean)
    mddv,mddd=mdd_trades(st)
    yr=st.groupby('year').net_pips.sum()
    anchor_rows.append(dict(X=int(r.X), entry=r.entry, L=int(r.L), ATR=int(r.ATR), n=int(r.n),
        mean=round(s_all['mean'],2), t=round(s_all['t'],2), wr=round(s_all['wr'],3),
        net_pct=round(s_all['net_pct'],1), cross=int(s_all['cross']), mdd=round(mddv,0),
        yr=yr, oos_mean=round(s_os['mean'],2), train_mean=round(s_tr['mean'],2),
        oos_t=round(s_os['t'],2), oos_cross=int(s_os['cross'])))
    print('anchor X=%d %s L=%d ATR=%d n=%d mean=%.2f net%%=%.0f t=%.2f cross=%d oos_n=%d oos_mean=%.2f' % (r.X,r.entry,int(r.L),int(r.ATR),int(r.n),s_all['mean'],s_all['net_pct'],s_all['t'],s_all['cross'],int(r.oos_n),s_os['mean']), flush=True)

def yr_str(yrd):
    if yrd is None or (hasattr(yrd,'empty') and yrd.empty): return '-'
    return ','.join(f"{int(y)%100}:{v/1000:+.1f}k" for y,v in sorted(yrd.items()))

rows=[dict(X='BASE', entry='market', L='-', ATR='-', n=base_stats['n'], mean=round(base_mean,2),
        t=round(base_stats['t'],2), wr=round(base_stats['wr'],3), net_pct=0.0, cross=base_stats['cross'],
        mdd=round(base_mdd,0), по_годам='-', train_mean=None, oos_mean=None, oos_t=None, oos_cross=None)]
for a in anchor_rows:
    rows.append(dict(X=a['X'], entry=a['entry'], L=a['L'], ATR=a['ATR'], n=a['n'],
        mean=a['mean'], t=a['t'], wr=a['wr'], net_pct=a['net_pct'], cross=a['cross'], mdd=a['mdd'],
        по_годам=yr_str(a['yr']), train_mean=a['train_mean'], oos_mean=a['oos_mean'],
        oos_t=a['oos_t'], oos_cross=a['oos_cross']))
adf=pd.DataFrame(rows)
adf.to_csv(f'{OUT}/anchors.csv', index=False)
print(adf.to_string(), flush=True)

best=adf[adf.X!='BASE'].sort_values('net_pct', ascending=False)
verdict='DEAD_PRESCREEN'
if len(best):
    b=best.iloc[0]
    if b.oos_mean<=0: verdict='DEAD_OOS'
    elif b.net_pct>50 and b.cross>=7 and abs(b.t)>tcrit and b.n>=30: verdict='LIVE_EDGE'
    else: verdict='DEAD_DEFLOATED'
print('VERDICT:', verdict, flush=True)
open(f'{OUT}/verdict.txt','w').write(verdict+'\n')
open(f'{OUT}/tcrit.txt','w').write(str(tcrit)+'\n')
json.dump(dict(pairs=pairs, n_events=int(len(baseline)), n_trades=int(len(trades)),
    commission=COMMISSION, pip_size={k:str(v) for k,v in PIP.items()}, n_combo=int(len(CB)),
    tcrit=tcrit, verdict=verdict, base={**base_stats,'mdd':base_mdd},
    base_mdd_det={k:round(float(v),0) for k,v in base_mdd_det.items()},
    anchors=[{**{k:(v.to_dict() if hasattr(v,'to_dict') else v) for k,v in a.items()}} for a in anchor_rows]),
    open(f'{OUT}/meta.json','w'), indent=1)
print('DONE', flush=True)