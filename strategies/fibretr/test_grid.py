#!/usr/bin/env python3
"""Сравнить grid движка (_run_mtm) vs эталона; найти первые расхождения i0."""
import os
os.environ.setdefault('PRES_YEAR','2026')
import numpy as np, pandas as pd
import portfolio_backtest as PB
import run_fibretr_live as R

fg = PB.fibo_trades_unified(); gs = PB.grid_trades_unified()
df = pd.DataFrame([('fibo',)+t for t in fg] + [('grid',)+t for t in gs],
                  columns=['strat','pair','te','tx','en','st','ex','short'])
prs = sorted(set(df['pair']))
s = pd.to_datetime(df['te'].min(), unit='s').strftime('%Y-%m-%d')
e = pd.to_datetime(df['tx'].max(), unit='s').strftime('%Y-%m-%d')

# --- эталон grid (load_ticker_bars в окне [s,e]) ---
m1={}
for p in prs:
    try: bars=PB.FB.load_ticker_bars(p,s,e)
    except: continue
    m1[p]=pd.DataFrame({'ts':[b['ts'].timestamp() for b in bars],'px':[b['prc'] for b in bars]})
grid_ref = np.unique(np.concatenate([m1[p]['ts'].values.astype('int64') for p in prs]))
grid_ref = grid_ref[(grid_ref>=int(df['te'].min())) & (grid_ref<=int(df['tx'].max()))]

# --- движок grid (через _run_mtm локально: bars за год, окно [s0,e0]) ---
raw={}
for p in prs:
    bb=PB.FB.load_ticker_bars(p,'2026-01-01','2026-12-31')
    if bb: raw[p]=bb
cfg=R.load_cfg(pg=None); eng=R.LiveEngine(cfg); eng.load_batch(raw)
trades=eng._fibo_trades()+eng._grid_trades()
# реплика grid-построения из _run_mtm
te_min=min(t[2] for t in trades); tx_max=max(t[3] for t in trades)
from datetime import datetime, timezone
def _day_start(ts,m):
    dt=datetime.fromtimestamp(ts,tz=timezone.utc)
    return int((dt.replace(hour=0,minute=0) if m=='en' else dt.replace(hour=23,minute=59,second=59)).timestamp())
s0=_day_start(te_min,'en'); e0=_day_start(tx_max,'ex')
_ts=lambda b: int(b['ts'].timestamp()) if hasattr(b['ts'],'timestamp') else int(b['ts'])
bw={p:[b for b in raw[p] if s0<=_ts(b)<=e0] for p in raw}
all_ts=np.concatenate([np.array([_ts(b) for b in bw.get(p,[])],dtype='int64') for p in prs])
grid_eng=np.unique(all_ts); grid_eng=grid_eng[(grid_eng>=te_min)&(grid_eng<=tx_max)]

print('grid_ref',len(grid_ref),'grid_eng',len(grid_eng))
if len(grid_ref)==len(grid_eng) and np.array_equal(grid_ref,grid_eng):
    print('GRID IDENTICAL')
else:
    print('GRID DIFF!')
    print(' first ref',grid_ref[:3],'first eng',grid_eng[:3])
    print(' last ref',grid_ref[-3:],'last eng',grid_eng[-3:])
    print(' first idx differ:')
    for k in range(min(len(grid_ref),len(grid_eng))):
        if grid_ref[k]!=grid_eng[k]:
            print('  at',k,'ref',grid_ref[k],'eng',grid_eng[k]); break

# i0 для конкретных сдело�� бара 7665 (те что в diff: usdcad1.390853, usdjpy158.0135, usdchf0.800556)
target={('usdcad',1.390853),('usdjpy',158.0135),('usdchf',0.800556)}
print('--- i0 для целевых сделок ---')
for strat,t in [('fibo',t) for t in fg]:
    p,et,xt,en,st,hh,sh=t
    if (p,round(en,8)) in {(k[0],k[1]) for k in target}:
        i0r=int(np.searchsorted(grid_ref,et)); i0e=int(np.searchsorted(grid_eng,et))
        print('  ',p,round(en,6),'et',et,'i0ref',i0r,'i0eng',i0e)
