#!/usr/bin/env python3
"""MTM полного ГО для ГРИДА-на-сильных-импульсах с УСИЛИТЕЛЯМИ.
База — копия grid_mtm_fullgo.py (grid_trades каузально: SHORT hi>=lev&lo<=lev).
Усилители (env, выкл по умолчанию → бит-в-бит база):
  AMP_COMPOUND = 1   реинвест: nom = eq*RISK/sd (от тек. equity)
  AMP_PYR_STEP = >0  profit-distance пирамидинг (в R от стоп-дистанции):
                     базовый вход каскадит добавку при ходе в прибыль на PSTEP×sd,
                     номинал AMP_PYR_FRAC×базы, до AMP_PYR_MAX. База+добавки имеют
                     ТОТ ЖЕ exit_pr (TP/стоп из grid_trades) — закрываются вместе.
Трейлинг НЕ применяется: грид вых��дит по фикс. TP/стопу, трейлить нечего.
Арг: argv[1]=risks(','), env PRES_YEAR/PRES_PAIRS/PRES_FRAC.
"""
import sys, os, json
import numpy as np, pandas as pd
from datetime import timezone
sys.path.insert(0,'/home/user/projects/tqa-f')
sys.path.insert(0,'/home/user/projects/tqa-f/research/h6-fibretr')
from strategies.trend_sma.data_provider import load_ticker_bars
from sweep_fon_fibretr_v2 import Cache

CONF=(8.0,0.1,3.0,0.5)
LEV=40.0; START=100000.0

def _eb(n,d): 
    v=os.environ.get(n); return d if v is None else str(v)=='1'
CMP  = _eb('AMP_COMPOUND', False)
PSTEP= float(os.environ.get('AMP_PYR_STEP','0') or 0)
PFRAC= float(os.environ.get('AMP_PYR_FRAC','1') or 1)
PMAX = int(os.environ.get('AMP_PYR_MAX','3') or 0)
# направление догрузки: fwd=каскад в направлении прибыли (текущий), retr=ри-тест против направления,
# both=оба типа. Модель: 'l'=шорт(прибыль вниз), 's'=лонг(прибыль вверх).
PDIR = os.environ.get('AMP_PYR_DIR','fwd')
AMP_ON = CMP or PSTEP>0

def grid_trades(C, rat, rr, sa, dep, win=480, wout=480):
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
                if hi[j]>=lev and lo[j]<=lev: j0=j;break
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
    trades=[]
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
    for t in tr: obi.setdefault(t[1],[]).append(t)
    eq=START; mu=0.0; op=[]; fil=0; skip=0; wins=0; lost=0; pyr_adds=0
    eqarr=np.zeros(len(grid))
    def close_pnl(en,exit_pr,side):
        return (en-exit_pr)/en if side=='l' else (exit_pr-en)/en
    # o = (i1,p,en,st,ex,side,nom,pyr)  # 'l'=фейд LONG-импульса=шорт у вершины (прибыль вниз)
    for i in range(len(grid)):
        first=[]; rest=[]
        for o in op:
            if i>=o[0]: first.append(o)
            else: rest.append(o)
        for (i1,p,en,st,ex,side,nom,pyr) in first:
            pnl=nom*close_pnl(en,ex,side); eq+=pnl
            wins+=pnl>0; lost+=pnl<=0; mu-=nom/LEV
        op=rest
        # открыть новые (базовые)
        for t in obi.get(i,[]):
            pair,i0,i1,en,st,ex,side=t
            if i1<=i or en<=0: continue
            if FRAC is not None:
                nom=(eq if CMP else START)*FRAC
            else:
                sd=abs(st-en)/en
                if sd<=0: continue
                nom=(eq if CMP else START)*RISK/sd
            if mu+nom/LEV>eq: skip+=1; continue
            mu+=nom/LEV; op.append((i1,pair,en,st,ex,side,nom,0)); fil+=1
        if PSTEP>0:
            # пирамидинг по направлению AMP_PYR_DIR.
            # 'l'=шорт(прибыль при падении), 's'=лонг(прибыль при росте).
            # fwd: добавка В направлении прибыли (каскад глубже от входа).
            # retr: добавка на ри-тесте ПРОТИВ направления (в шорте — при подскоке к вершине, в лонге — при откатке к дну).
            # both: обе (каскад по каждому типу). Добавки закрываются вместе с базой (тот же exit_pr).
            addl=[]
            for oi,o in enumerate(op):
                i1,p,en,st,ex,side,nom,pyr=o
                if pyr>PMAX: continue          # лимит добавок
                sd=abs(st-en)/en
                if sd<=1e-9: continue
                pxo=pxg[p][i]; nxt=pyr+1
                if side=='l':   # шорт: прибыль при падении
                    fwdlvl=en*(1-nxt*PSTEP*sd); fwdhit=pxo<=fwdlvl
                    retlvl =en*(1+nxt*PSTEP*sd); rethit=pxo>=retlvl
                else:           # лонг: прибыль при росте
                    fwdlvl=en*(1+nxt*PSTEP*sd); fwdhit=pxo>=fwdlvl
                    retlvl =en*(1-nxt*PSTEP*sd); rethit=pxo<=retlvl
                do_fwd=(PDIR in('fwd','both')) and fwdhit
                do_ret=(PDIR in('retr','both')) and rethit
                if not(do_fwd or do_ret): continue
                anom=nom*PFRAC
                if mu+anom/LEV<=eq:
                    op[oi]=(i1,p,en,st,ex,side,nom,pyr+1)   # счётчик каскадов растёт каждым типом
                    addl.append((i1,p,(fwdlvl if do_fwd else retlvl),st,ex,side,anom,1))  # добавка
            for ao in addl: op.append(ao)
            pyr_adds+=len(addl)
        pnl=0.0
        for (i1,p,en,st,ex,side,nom,pyr) in op:
            if p not in pxg: continue
            pxo=pxg[p][i]; pnl+= nom*(en-pxo)/en if side=='l' else nom*(pxo-en)/en
        eqarr[i]=eq+pnl
    peak=np.maximum.accumulate(eqarr); dd=((eqarr-peak)/peak).min()
    ret=(eqarr[-1]/eqarr[0]-1)*100
    amptag='CMP' if CMP else ''
    if PSTEP>0: amptag+=f' PYR{PSTEP:g}×{PFRAC:g}x{PMAX}'
    print(f'YEAR={YR} RISK={RISK} FRAC={FRAC} rat={CONF[0]} rr={CONF[1]} sa={CONF[2]} dep={CONF[3]}{amptag}: '
          f'events={len(df)} filled={fil} gate_skip={skip} pyr_adds={pyr_adds} '
          f'WR={wins/(wins+lost)*100:.1f}% ret={ret:+.1f}% MaxDD={dd*100:.2f}%')

if __name__=='__main__':
    YEAR=int(os.environ.get('PRES_YEAR','2026'))
    pairs=os.environ.get('PRES_PAIRS','eurusd,gbpusd,usdjpy,usdchf,audusd,nzdusd,usdcad,audjpy,euraud').split(',')
    FRAC=float(os.environ['PRES_FRAC']) if os.environ.get('PRES_FRAC') else None
    for RISK in [float(x) for x in sys.argv[1].split(',') if x]:
        run_year(YEAR,pairs,RISK,FRAC)
