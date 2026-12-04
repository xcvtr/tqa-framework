#!/usr/bin/env python3
"""Точный по-сделочный diff движок vs эталон: первый расходящийся вход."""
import os, json, sys
os.environ.setdefault('PRES_YEAR','2026'); os.environ.setdefault('SLIP','0.0001')
os.environ.setdefault('REINV','1.0'); os.environ.setdefault('CAP','20.0'); os.environ.setdefault('PRIO','fibo')
import numpy as np, pandas as pd
import portfolio_backtest as PB
import run_fibretr_live as R

# ---- эталон: fills как список вхождений ----
fg = PB.fibo_trades_unified(); gs = PB.grid_trades_unified()
rows = [('fibo',)+t for t in fg] + [('grid',)+t for t in gs]
df = pd.DataFrame(rows, columns=['strat','pair','ts_entry','ts_exit','entry','stop','exit_pr','short'])
df = df.sort_values('ts_entry').reset_index(drop=True)
prs = sorted(set(df['pair']))
s = pd.to_datetime(df['ts_entry'].min(), unit='s').strftime('%Y-%m-%d')
e = pd.to_datetime(df['ts_exit'].max(), unit='s').strftime('%Y-%m-%d')
m1 = {}
for p in prs:
    try: bars = PB.FB.load_ticker_bars(p, s, e)
    except: continue
    m1[p] = pd.DataFrame({'ts':[b['ts'].timestamp() for b in bars], 'px':[b['prc'] for b in bars]})
grid = np.unique(np.concatenate([m1[p]['ts'].values.astype('int64') for p in prs]))
grid = grid[(grid >= int(df['ts_entry'].min())) & (grid <= int(df['ts_exit'].max()))]
gi = {p:m1[p]['ts'].values.astype('int64') for p in prs}; px = {p:m1[p]['px'].values for p in prs}
pxg = {p:px[p][np.clip(np.searchsorted(gi[p],grid,side='right')-1,0,len(px[p])-1)] for p in prs}
tr = []
for _, r in df.iterrows():
    i0 = int(np.searchsorted(grid, r['ts_entry'])); i1 = int(np.searchsorted(grid, r['ts_exit']))
    tr.append((r['strat'],r['pair'],i0,i1,r['entry'],r['stop'],r['exit_pr'],r['short']))
tr.sort(key=lambda x:(x[2],0 if x[0]=='fibo' else 1))
obi = {}
for t in tr: obi.setdefault(t[2],[]).append(t)
RF=0.003; RG=0.0015; LEV=PB.LEV; START=PB.START; REINV=1.0; CAP=20.0; SLIP=0.0001
MAXLEV=float(os.environ.get('MAXLEV','0'))
def close_pnl(short,en,pxo): return ((pxo-en)/en) if not short else ((en-pxo)/en)
def slip_en(short,e): return e*(1-SLIP) if short else e*(1+SLIP)
eq=START; mu=0.0; op=[]; ref=[]
for i in range(len(grid)):
    emod=START+REINV*(eq-START)
    if CAP>0 and emod>START*CAP: emod=START*CAP
    keep=[]
    for o in op:
        strat,pair,i1,en,st,ex,short,nom=o
        if i>=i1:
            pxo=ex if ex>0 else pxg[pair][i]; pnl=nom*close_pnl(short,en,pxo*(1-SLIP) if short else pxo*(1+SLIP))
            eq+=pnl; mu-=nom/LEV
        else: keep.append(o)
    nk2=[]
    for o in keep:
        strat,pair,i1,en,st,ex,short,nom=o
        if ex>0: nk2.append(o); continue
        if (pxg[pair][i]<=st) if not short else (pxg[pair][i]>=st):
            pnl=nom*close_pnl(short,en,st*(1-SLIP) if short else st*(1+SLIP)); eq+=pnl; mu-=nom/LEV
        else: nk2.append(o)
    op=nk2
    for t in obi.get(i,[]):
        strat,pair,i0,i1,en,st,ex,short=t
        if i1<=i or en<=0: continue
        sd=abs(st-en)/en
        if sd<=0: continue
        risk=RF if strat=='fibo' else RG; nom=emod*risk/sd
        if MAXLEV>0:
            room=MAXLEV*eq-mu*LEV
            if room<=0: continue
            if nom>room: nom=room
        if mu+nom/LEV>emod: continue
        mu+=nom/LEV; op.append((strat,pair,i1,slip_en(short,en),st,ex,short,nom)); ref.append((strat,pair,i,round(en,8)))

# ---- движок ----
cfg = R.load_cfg(pg=None); cfg['START']=PB.START; cfg['LEV']=PB.LEV; cfg['MAXLEV']=MAXLEV
eng = R.LiveEngine(cfg); eng._fills=[]
raw={}
for p in prs:
    bb = PB.FB.load_ticker_bars(p, '2026-01-01', '2026-12-31')
    if bb: raw[p]=bb
eng.load_batch(raw); eng._run_mtm(eng._fibo_trades()+eng._grid_trades())
engf = [tuple(e) for e in eng._fills]

print('REF fills', len(ref), ' ENG fills', len(engf))
# compare in-order up to first divergence
n=min(len(ref),len(engf))
firstdiff=None
for k in range(n):
    if ref[k]!=engf[k]:
        firstdiff=k; break
print('first divergence at fill #', firstdiff)
if firstdiff is not None:
    print('  REF:', ref[max(0,firstdiff-3):firstdiff+4])
    print('  ENG:', engf[max(0,firstdiff-3):firstdiff+4])
# tail counts
print('REF tail:', ref[-5:]); print('ENG tail:', engf[-5:])
