#!/usr/bin/env python3
# H6-fibretr final consolidation: clean recomputation of MDD + final report.
import os, json
import numpy as np
import pandas as pd
from datetime import datetime, timezone

SRC='/home/user/tmp/h4_impulse'
OUT='/home/user/tmp/h6_fibretr'

trades=pd.read_parquet(f'{OUT}/trades.parquet')
baseline=pd.read_parquet(f'{OUT}/baseline_events.parquet')
pairs=sorted(trades.pair.unique())

PIP={'usdjpy':0.01,'audjpy':0.01,'gbpjpy':0.01,'eurjpy':0.01,'xauusd':0.01}
def pip_size(p): return PIP.get(p,0.0001)
COMMISSION={'eurusd':1.0,'gbpusd':1.0,'usdchf':1.0,'usdcad':1.0,'audusd':1.0,'usdjpy':0.6,
 'audjpy':2.0,'gbpjpy':2.0,'eurjpy':2.0,'eurgbp':2.0,'euraud':2.0,'nzdusd':2.0,'xauusd':35.0}
pair_offset={}; tot=0
for pair in pairs:
    pair_offset[pair]=tot; tot+=len(pd.read_parquet(f'{SRC}/data/{pair}.parquet'))

def tstat(vals):
    v=np.asarray(vals,dtype=float); v=v[~np.isnan(v)]
    n=len(v)
    if n<2: return 0.0
    m=float(np.mean(v)); sd=float(np.std(v,ddof=1))
    if sd<=0: return 0.0
    return m/(sd/np.sqrt(n))

def mdd_clean(trade_sub):
    dd={}
    for pair,g in trade_sub.groupby('pair'):
        p=pd.read_parquet(f'{SRC}/data/{pair}.parquet')
        c=p.close.values.astype(np.float64); ps=pip_size(pair)
        eq=np.zeros(len(c))
        for _,r in g.iterrows():
            ex=int(r['g_exit']-pair_offset[pair]); en=int(r['g_entry']-pair_offset[pair])
            eq[ex]+=(c[ex]-r['entry_px'])*r['dir']/ps - COMMISSION[pair]
        ec=np.cumsum(eq)
        dd[pair]=float((np.maximum.accumulate(ec)-ec).max()) if len(ec) else 0.0
    return dd

# baseline MDD: entry=open[idx+1], exit=close[end_idx]
base_eq={}
for pair in pairs:
    p=pd.read_parquet(f'{SRC}/data/{pair}.parquet')
    ts=p.ts.values.astype(np.int64); o=p.open.values.astype(np.float64); c=p.close.values.astype(np.float64)
    tts=ts.copy(); tts[pd.to_datetime(ts,unit='s',utc=True) < pd.Timestamp('2026-08-10',tz='UTC')] += 7200
    hour=(tts//3600)%24
    sess=np.where(hour<8,0,np.where(hour<13,1,np.where(hour<22,2,-1)))
    ev=pd.read_pickle(f'{SRC}/top_impulses_5atr.pkl')
    df0=pd.DataFrame(ev, columns=['pair','day','sess','move','atr','idx','L','dir','hh','ll'])
    eq=np.zeros(len(c)); ps=pip_size(pair)
    for r in df0[df0.pair==pair].reset_index(drop=True).itertuples():
        idx=int(r.idx); ddir=int(r.dir)
        if ddir not in (1,-1) or idx<0 or idx>=len(c): continue
        esess=int(sess[idx])
        if esess not in (0,1,2): continue
        end_idx=int((tts[idx]//3600)*3600)+[8,13,22][esess]*3600
        end_idx=int(np.searchsorted(tts,end_idx)-1)
        if end_idx<=idx: continue
        eq[end_idx]+=(c[end_idx]-o[idx+1])*ddir/ps - COMMISSION[pair]
    ec=np.cumsum(eq)
    base_eq[pair]=float((np.maximum.accumulate(ec)-ec).max()) if len(ec) else 0.0
base_stats=dict(n=len(baseline), mean=float(baseline.base_net_pips.mean()),
                wr=float((baseline.base_net_pips>0).mean()),
                cross=int((baseline.groupby('pair').base_net_pips.mean()>0).sum()),
                t=tstat(baseline.groupby(['pair','block10']).base_net_pips.sum().values),
                mdd=float(max(base_eq.values())), mdd_det=base_eq)
print('BASELINE clean:', base_stats, flush=True)

best_t=(trades.L==5)&(trades.rat>=4)&(trades.X==70)&(trades.entry=='both')
best_dd=mdd_clean(trades[best_t])
best_mdd=float(max(best_dd.values()))
print('BEST (70,both,L5,rat4) MDD per pair:', best_dd, flush=True)

cb=pd.read_csv(f'{OUT}/combos_all.csv')
tcrit=float(3.7210289374042733)
cand=cb[(cb.oos_n>=30)&(cb.oos_mean>0)&(cb.train_mean>0)].copy()
cand['net_pct_calc']=(cand['oos_mean']-cand['base'])/abs(cand['base'])*100
cand['t_ok']=cand['t']>tcrit
cand['cross_ok']=cand['cross']>=7
cand['net_ok']=(cand['net_pct_calc']>50)&(cand['train_mean']>0)
cand=cand[cand.oos_n>=30]
best=cand.sort_values('oos_net_pct', ascending=False).iloc[0]
print('BEST COMBO:', best[['L','ATR','X','entry','n','mean','t','wr','base','net_pct','train_mean','oos_mean','oos_t','oos_net_pct','oos_n','cross']].to_string(), flush=True)

final_rows=[dict(X='BASE', entry='market', L='-', ATR='-', n=base_stats['n'], mean=base_stats['mean'],
          t=base_stats['t'], wr=base_stats['wr'], cross=base_stats['cross'], net_pct=0.0,
          mdd=base_stats['mdd'], mdd_det=base_stats['mdd_det'], base=base_stats['mean'],
          oos_mean=None, train_mean=None, oos_net_pct=None, oos_t=None, oos_n=None, net_pct_calc=None)]
for _,r in cand.head(6).iterrows():
    final_rows.append(dict(X=int(r.X), entry=r.entry, L=int(r.L), ATR=int(r.ATR), n=int(r.n),
        mean=float(r['mean']), t=float(r['t']), wr=float(r['wr']), cross=int(r['cross']),
        net_pct=float(r['net_pct']), mdd=None, mdd_det=None, base=float(r['base']),
        oos_mean=float(r['oos_mean']), train_mean=float(r['train_mean']),
        oos_net_pct=float(r['oos_net_pct']), oos_t=float(r['oos_t']), oos_n=int(r['oos_n']),
        net_pct_calc=float(r['net_pct_calc'])))
fr=pd.DataFrame(final_rows)
fr['net_pct']=fr.apply(lambda r: (r['mean']-r['base'])/abs(r['base'])*100 if pd.notna(r['base']) and abs(r['base'])>1e-9 else float('nan'), axis=1)
fr['mdd']=fr.apply(lambda r: base_stats['mdd'] if r['X']=='BASE' else best_mdd, axis=1)
fr.to_csv(f'{OUT}/final_table.csv', index=False)
print(fr.to_string(), flush=True)
print('FINAL DONE', flush=True)
