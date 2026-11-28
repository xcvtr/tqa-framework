#!/usr/bin/env python3
"""MTM полного ГО для ГРИДА-на-сильных-импульсах (rat=8 dep=0.5 sa=3 rr=0.1),
сайзинг по стоп-дистанции как fibretr_mtm_sweep2: nom=START*RISK/sd, LEV, M1-грид.
Подгонка RISK под MaxDD фибо (13.75% на 2026)."""
import sys, os, json
import numpy as np, pandas as pd
from datetime import timezone
sys.path.insert(0,'/home/user/projects/tqa-f')
sys.path.insert(0,'/home/user/projects/tqa-f/research/h6-fibretr')
from strategies.trend_sma.data_provider import load_ticker_bars
from sweep_fon_fibretr_v2 import Cache

CONF=(8.0,0.1,3.0,0.5)
LEV=40.0; START=100000.0

def grid_trades(C, rat, rr, sa, dep, win=480, wout=480):
    """Сделки грида с entry/stop/exit-bar для MTM: [(pair, i0, i1, entry, stop, side)]."""
    m=len(C.bars); hi,lo,cl,atr,ts=C.hi,C.lo,C.cl,C.atr,C.ts_int
    out=[]
    for (t,d,hh,ll) in C.events(rat):
        move=hh-ll
        a_t=atr[t] if np.isfinite(atr[t]) and atr[t]>0 else move/max(rat,1e-9)
        side=1 if d=='LONG' else -1
        if side==1:
            lev=hh-rr*move; j0=None
            for j in range(t+1,min(t+1+win,m)):
                if hi[j]>=lev and lo[j]<=lev: j0=j;break
            if j0 is None: continue
            entry=lev; a_ent=atr[j0] if np.isfinite(atr[j0]) and atr[j0]>0 else a_t
            stop=entry+sa*a_ent; tp=entry-dep*move; ej=None; ex=None
            for j in range(j0+1,min(j0+1+wout,m)):
                if lo[j]<=tp: ej=j;ex=tp;break
                if hi[j]>=stop: ej=j;ex=stop;break
            if ej is None:
                ep=C.session_end_pos(j0)
                k=min(j0+wout,m-1) if ep is None else min(j0+wout,m-1,ep)
                if k<=j0: continue
                ej=k;ex=cl[k]
            out.append((C.p,j0,ej,entry,stop,ex,side))
        else:
            lev=ll+rr*move; j0=None
            for j in range(t+1,min(t+1+win,m)):
                if hi[j]>=lev: j0=j;break
            if j0 is None: continue
            entry=lev; a_ent=atr[j0] if np.isfinite(atr[j0]) and atr[j0]>0 else a_t
            stop=entry-sa*a_ent; tp=entry+dep*move; ej=None; ex=None
            for j in range(j0+1,min(j0+1+wout,m)):
                if hi[j]>=tp: ej=j;ex=tp;break
                if lo[j]<=stop: ej=j;ex=stop;break
            if ej is None:
                ep=C.session_end_pos(j0)
                k=min(j0+wout,m-1) if ep is None else min(j0+wout,m-1,ep)
                if k<=j0: continue
                ej=k;ex=cl[k]
            out.append((C.p,j0,ej,entry,stop,ex,side))
    return out

def run_year(YR, pairs, RISK, FRAC=None):
    import importlib, sweep_fon_fibretr_v2 as SW2
    os.environ['PRES_YEAR']=str(YR); importlib.reload(SW2)
    from sweep_fon_fibretr_v2 import Cache
    trades=[]  # (pair, i0, i1_ts, entry, stop, exit_pr, side)
    for p in pairs:
        C=Cache(p)
        for (pair,j0,ej,entry,stop,ex,side) in grid_trades(C,*CONF):
            trades.append((pair,int(C.ts_int[j0]),int(C.ts_int[ej]),entry,float(stop),float(ex),
                           's' if side==-1 else 'l'))
    if not trades: print('no trades'); return
    df=pd.DataFrame(trades,columns=['pair','ts_entry','ts_exit','entry','stop','exit_pr','side'])
    df=df.sort_values('ts_entry').reset_index(drop=True)
    prs=sorted(df['pair'].unique())
    m1={}
    for p in prs:
        s=pd.to_datetime(df['ts_entry'].min(),unit='s').strftime('%Y-%m-%d')
        e=pd.to_datetime(df['ts_exit'].max(),unit='s').strftime('%Y-%m-%d')
        bars=load_ticker_bars(p,s,e)
        m1[p]=pd.DataFrame({'ts':[b['ts'].astimezone(timezone.utc).timestamp() if hasattr(b['ts'],'tzinfo') else b['ts'].timestamp() for b in bars],
                            'px':[float(b['prc']) for b in bars]})
    grid=np.unique(np.concatenate([m1[p]['ts'].values.astype('int64') for p in prs]))
    tmin=int(df['ts_entry'].min()); tmax=int(df['ts_exit'].max())
    grid=grid[(grid>=tmin)&(grid<=tmax)]
    gi={p:m1[p]['ts'].values.astype('int64') for p in prs}; px={p:m1[p]['px'].values for p in prs}
    pxg={}
    for p in prs:
        idx=np.searchsorted(gi[p],grid,side='right')-1
        pxg[p]=px[p][np.clip(idx,0,len(px[p])-1)]
    tr=[]
    for _,r in df.iterrows():
        i0=int(np.searchsorted(grid,r['ts_entry'])); i1=int(np.searchsorted(grid,r['ts_exit']))
        tr.append((r['pair'],i0,i1,r['entry'],r['stop'],r['exit_pr'],r['side']))
    tr.sort(key=lambda x:x[1]); obi={}
    for t in tr: obi.setdefault(t[1],[]).append(t)  # по i0 (вход)
    eq=START; mu=0.0; op=[]; fil=0; skip=0; wins=0; lost=0
    eqarr=np.zeros(len(grid))
    # Закрытие строго по exit_pr (интрабар hi/lo уже учтён). Грид фейдит импульс:
    # side='l' (LONG-импульс) = фактический шорт у вершины, профит=(entry-ex).
    def close_pnl(en,exit_pr,side):
        return (en-exit_pr)/en if side=='l' else (exit_pr-en)/en
    for i in range(len(grid)):
        # 1. реализованные закрытия по exit_pr (позиция достигла бара o[0]=i1)
        first=[]; rest=[]
        for o in op:
            if i>=o[0]: first.append(o)
            else: rest.append(o)
        for (i1,p,en,ex,side,nom) in first:
            pnl=nom*close_pnl(en,ex,side); eq+=pnl
            wins+=pnl>0; lost+=pnl<=0; mu-=nom/LEV
        op=rest
        # 2. открыть новые
        for t in obi.get(i,[]):
            pair,i0,i1,en,st,ex,side=t
            if i1<=i or en<=0: continue
            if FRAC is not None:
                nom=START*FRAC
            else:
                sd=abs(st-en)/en
                if sd<=0: continue
                nom=START*RISK/sd
            if mu+nom/LEV>eq: skip+=1; continue
            mu+=nom/LEV; op.append((i1,pair,en,ex,side,nom)); fil+=1
        # 3. м��ркировка открытых по close пары (equity-кривая), тот же знак фейда
        pnl=0.0
        for (i1,p,en,ex,side,nom) in op:
            if p not in pxg: continue
            pxo=pxg[p][i]; pnl+= nom*(en-pxo)/en if side=='l' else nom*(pxo-en)/en
        eqarr[i]=eq+pnl
    peak=np.maximum.accumulate(eqarr); dd=((eqarr-peak)/peak).min()
    ret=(eqarr[-1]/eqarr[0]-1)*100
    print(f'YEAR={YR} RISK={RISK} FRAC={FRAC} rat={CONF[0]} rr={CONF[1]} sa={CONF[2]} dep={CONF[3]}: '
          f'events={len(df)} filled={fil} gate_skip={skip} '
          f'WR={wins/(wins+lost)*100:.1f}% ret={ret:+.1f}% MaxDD={dd*100:.2f}%')

if __name__=='__main__':
    YEAR=int(os.environ.get('PRES_YEAR','2026'))
    pairs=os.environ.get('PRES_PAIRS','eurusd,gbpusd,usdjpy,usdchf,audusd,nzdusd,usdcad,audjpy,euraud').split(',')
    FRAC=float(os.environ['PRES_FRAC']) if os.environ.get('PRES_FRAC') else None
    for RISK in [float(x) for x in sys.argv[1].split(',') if x]:
        run_year(YEAR,pairs,RISK,FRAC)
