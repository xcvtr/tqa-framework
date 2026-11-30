#!/usr/bin/env python3
"""Прямая сверка eq/закрытых/MTM движка vs эталона в одном процессе."""
import os, sys, io, contextlib
os.environ.setdefault('PRES_YEAR','2026')
os.environ.setdefault('SLIP','0.0001')
os.environ.setdefault('REINV','1.0')
os.environ.setdefault('CAP','20.0')
os.environ.setdefault('RISK_F','0.003')
os.environ.setdefault('RISK_G','0.0015')
os.environ.setdefault('PRIO','fibo')
sys.path.insert(0,'/home/user/projects/tqa-f')
sys.path.insert(0,'/home/user/projects/tqa-f/research/h6-fibretr')
import fibretr_mtm_amp as FB
from run_fibretr_live import LiveEngine, load_cfg
import portfolio_backtest as PB

# ---- ETALON: перехватить eq-spnl-rem и eqarr[-1] ----
import numpy as np
# реплика run() ровно как в portfolio_backtest (читая те же модульные константы)
RF=0.003; RG=0.0015; SLIP=PB.SLIP; REINV=PB.REINV; CAP=PB.CAP; LEV=PB.LEV; START=PB.START
YEAR=PB.YEAR; PRIO=PB.PRIO; first=PRIO
fg=PB.fibo_trades_unified(); gs=PB.grid_trades_unified()
rows=[('fibo',)+t for t in fg]+[('grid',)+t for t in gs]
df=__import__('pandas').DataFrame(rows,columns=['strat','pair','ts_entry','ts_exit','entry','stop','exit_pr','short']).sort_values('ts_entry')
prs=sorted(set(df['pair']))
s=__import__('pandas').to_datetime(df['ts_entry'].min(),unit='s').strftime('%Y-%m-%d')
e=__import__('pandas').to_datetime(df['ts_exit'].max(),unit='s').strftime('%Y-%m-%d')
m1={}
for p in prs:
    b=PB.FB.load_ticker_bars(p,s,e); m1[p]=__import__('pandas').DataFrame({'ts':[x['ts'].timestamp() for x in b],'px':[x['prc'] for x in b]})
grid=np.unique(np.concatenate([m1[p]['ts'].values.astype('int64') for p in prs])); grid=grid[(grid>=int(df['ts_entry'].min()))&(grid<=int(df['ts_exit'].max()))]
gi={p:m1[p]['ts'].values.astype('int64') for p in prs}; px={p:m1[p]['px'].values for p in prs}
pxg={p:px[p][np.clip(np.searchsorted(gi[p],grid,side='right')-1,0,len(px[p])-1)] for p in prs}
tr=[]
for _,r in df.iterrows():
    i0=int(np.searchsorted(grid,r['ts_entry'])); i1=int(np.searchsorted(grid,r['ts_exit']))
    tr.append((r['strat'],r['pair'],i0,i1,r['entry'],r['stop'],r['exit_pr'],r['short']))
tr.sort(key=lambda x:(x[2], 0 if x[0]==first else 1))
obi={}
for t in tr: obi.setdefault(t[2],[]).append(t)
eq=START; mu=0.0; op=[]; close_pnl=lambda sh,en,pxo:((pxo-en)/en) if not sh else((en-pxo)/en)
slip_px=lambda sh,pxo: pxo*(1-SLIP) if sh else pxo*(1+SLIP)
slip_en=lambda sh,e: e*(1-SLIP) if sh else e*(1+SLIP)
spnl={'fibo':0.0,'grid':0.0}
for i in range(len(grid)):
    emod=START+REINV*(eq-START)
    if CAP>0 and emod>START*CAP: emod=START*CAP
    keep=[]
    for o in op:
        strat,pair,i1,en,st,ex,short,nom=o
        if i>=i1:
            pxo=ex if ex>0 else pxg[pair][i]
            pnl=nom*close_pnl(short,en,slip_px(short,pxo)); eq+=pnl; spnl[strat]+=pnl
        else: keep.append(o)
    newkeep=[]
    for o in keep:
        strat,pair,i1,en,st,ex,short,nom=o
        if ex>0: newkeep.append(o); continue
        if (pxg[pair][i]<=st) if not short else (pxg[pair][i]>=st):
            pnl=nom*close_pnl(short,en,slip_px(short,st)); eq+=pnl; spnl[strat]+=pnl
        else: newkeep.append(o)
    op=newkeep
    for t in obi.get(i,[]):
        strat,pair,i0,i1,en,st,ex,short=t
        if i1<=i or en<=0: continue
        sd=abs(st-en)/en
        if sd<=0: continue
        risk=RF if strat=='fibo' else RG
        nom=emod*risk/sd
        if mu+nom/LEV>emod: continue
        mu+=nom/LEV; op.append((strat,pair,i1,slip_en(short,en),st,ex,short,nom))
rem={'fibo':0.0,'grid':0.0}
for o in op:
    strat,pair,i1,en,st,ex,short,nom=o
    rem[strat]+=nom*close_pnl(short,en,pxg[pair][len(grid)-1])
print('REF  closed', {k:round(v) for k,v in spnl.items()}, 'openMTM', {k:round(v) for k,v in rem.items()})
print('REF  eq_final(closed+START)=',round(eq), 'tot(closed+MTM)=',round(eq-START+rem['fibo']+rem['grid']))

# ---- LIVE движок ----
cfg=load_cfg(pg=None); cfg['START']=FB.START; cfg['LEV']=FB.LEV
eng=LiveEngine(cfg); raw={}
for p in cfg['pairs'].split(','):
    try: raw[p]=PB.FB.load_ticker_bars(p,f'{YEAR}-01-01','2026-12-31')
    except: continue
eng.load_batch(raw)
eng._run_mtm(eng._fibo_trades()+eng._grid_trades())
print('ENG  spnl=',{k:round(v) for k,v in eng.spnl.items()})
print('ENG  eq=',round(eng.eq),' == closed+START?', round(eng.eq))
