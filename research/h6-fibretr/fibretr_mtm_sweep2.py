#!/usr/bin/env python3
"""MTM для h6-fibretr-M15 (вход в продолжение после отката), по контракту grid_v3 MTM:
сайзинг по стоп-дистанции, фикс. размер, полное ГО, плечо LEV, MTM по M1-гриду.
Стоп fibretr = пробой основания импульса (hh для long / ll для short) — "продолжение
сломалось". Выход без стопа — конец сессии (как в бэктесте), но стоп дистанция
используется ТОЛЬКО для сайзинга (RISK=1%): если цена дошла до стопа раньше конца
сессии — закрываемся по стопу (реалистично контролирует хвост риска).
"""
import pickle, sys, numpy as np, pandas as pd

BASE='/home/user/projects/tqa-f/'
import os; sys.path.insert(0, BASE)
from strategies.trend_sma.data_provider import load_ticker_bars
from strategies.fibretr.detect import detect

CACHE=BASE+'research/h6-fibretr/ampl_boost/_m1cache'
LEV=40.0; START=100000.0
X=70; ENTRY='both'; L=5; RAT=4.0; ATR_N=14
import sys as _s
def _pv(i,d):
    return d
if len(_s.argv)>2:  # argv: risk X rat L entry atr_n year
    X=int(_s.argv[2]); RAT=float(_s.argv[3]); L=int(_s.argv[4]); ENTRY=_s.argv[5]
    ATR_N=int(_s.argv[6]) if len(_s.argv)>6 else 14
TICKERS=(os.environ.get('PRES_PAIRS') or 'eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audcad,audnzd,audjpy,gbpnzd,audchf,euraud,chfjpy,eurgbp,eurchf,eurjpy,eurnzd,eurcad,eurnok,gbpaud,gbpcad,gbpchf,gbpjpy,usdnok,usdzar,usdrub,eurrub,usdmxn,usddkk,eurdkk,usdsek,eursek,cnyrub,tryrub,usdcny,eurcny,usdtry,eurtry,usdsgd,usdils').split(',')
YEAR=2026
if len(_s.argv)>7: YEAR=int(_s.argv[7])

def resample(bars):
    df=pd.DataFrame([{'ts':b['ts'],'o':b['opn'],'h':b['hi'],'l':b['lo'],'c':b['prc']} for b in bars]).set_index('ts')
    out=pd.DataFrame({'o':df['o'].resample('15min').first().dropna(),
                      'h':df['h'].resample('15min').max().dropna(),
                      'l':df['l'].resample('15min').min().dropna(),
                      'c':df['c'].resample('15min').last().dropna()}).dropna()
    return [{'ts':ts,'opn':float(o),'hi':float(h),'lo':float(l),'prc':float(c)}
            for ts,o,h,l,c in zip(out.index,out['o'],out['h'],out['l'],out['c'])]

def make_events(pair, bars15):
    """Возвращает список сделок (с событием): ts_entry M1, ts_exit конец сессии,
    entry_px, стоп_px, hh, ll, side."""
    out=[]
    events=detect(bars15,{'X':X,'entry':ENTRY,'L':L,'rat':RAT,'atr_n':ATR_N})
    cl=np.array([b['prc'] for b in bars15]); op=np.array([b['opn'] for b in bars15])
    hi=np.array([b['hi'] for b in bars15]); lo=np.array([b['lo'] for b in bars15])
    tss=np.array([int(b['ts'].timestamp()) for b in bars15],dtype='int64')
    import datetime
    for e in events:
        t=int(e['idx_impulse'])
        if t<0 or t>=len(cl)-1: continue
        ddir=1 if e['direction']=='LONG' else -1
        hh,ll=float(e['hh']),float(e['ll'])
        if not(np.isfinite(hh) and np.isfinite(ll)) or hh<=ll: continue
        end_dt=e['sess_end_ts'].replace(tzinfo=datetime.timezone.utc)
        end_ep=int(end_dt.timestamp())
        if end_ep<=tss[t]: continue
        w=slice(t+1,end_ep  )  # placeholder, ниже по индексам
        rng=hh-ll; f=X/100.0
        lvl=hh-f*rng if ddir==1 else ll+f*rng
        rmin=np.minimum.accumulate(lo[t+1:]); rmax=np.maximum.accumulate(hi[t+1:])
        wlen=len(rmin)
        if ddir==1:
            lim_pos=int(np.searchsorted(-rmin,-lvl,side='left')); lim_ok=lim_pos<wlen and rmin[lim_pos]<=lvl
            bo_pos=int(np.searchsorted(rmax,hh,side='right')); bo_ok=bo_pos<wlen and rmax[bo_pos]>hh
        else:
            lim_pos=int(np.searchsorted(rmax,lvl,side='left')); lim_ok=lim_pos<wlen and rmax[lim_pos]>=lvl
            bo_pos=int(np.searchsorted(-rmin,-ll,side='right')); bo_ok=bo_pos<wlen and rmin[bo_pos]<ll
        pos=-1; filled=False
        if ENTRY=='limit' and lim_ok: filled=True; pos=lim_pos; epx=lvl
        elif ENTRY=='breakout' and bo_ok: filled=True; pos=bo_pos; epx=hh if ddir==1 else ll
        elif ENTRY=='both':
            if lim_ok: filled=True; pos=lim_pos; epx=lvl
            elif bo_ok: filled=True; pos=bo_pos; epx=hh if ddir==1 else ll
        if not filled: continue
        # точный M1-ts входа: берём ts 15m-бара входа; для MTM нужен интервал [ts_entry, ts_exit]
        ts_entry=tss[t+1+pos]
        ts_exit=end_ep
        stop=ll if ddir==1 else hh
        out.append((pair,ts_entry,ts_exit,epx,stop,hh,ll,'l' if ddir==1 else 's'))
    return out

def load_m1(p, start_ts, end_ts):
    s=pd.to_datetime(start_ts,unit='s').strftime('%Y-%m-%d')
    e=pd.to_datetime(end_ts,unit='s').strftime('%Y-%m-%d')
    bars=load_ticker_bars(p, s, e)
    return pd.DataFrame({'ts':[b['ts'] for b in bars],'px':[b['prc'] for b in bars]})

def run_year(y, RISKS):
    trades=[]
    for p in TICKERS:
        try:
            bars=load_ticker_bars(p, f'{y}-01-01', f'{y}-12-31')
        except Exception as ex:
            continue
        b15=resample(bars)
        trades.extend(make_events(p,b15))
    if not trades:
        print('no trades'); return
    df=pd.DataFrame(trades,columns=['pair','ts_entry','ts_exit','entry','stop','hh','ll','side'])
    df=df.sort_values('ts_entry').reset_index(drop=True)
    pairs=sorted(df['pair'].unique())
    # grid M1 (int64 секунд)
    m1={}
    for p in pairs:
        m1[p]=load_m1(p,df['ts_entry'].min(),df['ts_exit'].max())
    g1=np.concatenate([m1[p]['ts'].values.astype('datetime64[s]').astype('int64') for p in pairs])
    tmin=df['ts_entry'].min(); tmax=df['ts_exit'].max()
    grid=np.unique(g1)
    grid=grid[(grid>=tmin)&(grid<=tmax)]
    gi={p:m1[p]['ts'].values.astype('datetime64[s]').astype('int64') for p in pairs}
    px={p:m1[p]['px'].values for p in pairs}
    pxg={}
    for p in pairs:
        idx=np.searchsorted(gi[p],grid,side='right')-1
        pxg[p]=px[p][np.clip(idx,0,len(px[p])-1)]
    tr=[]
    for _,r in df.iterrows():
        i0=int(np.searchsorted(grid,r['ts_entry'])); i1=int(np.searchsorted(grid,r['ts_exit']))
        tr.append((r['pair'],i0,i1,r['entry'],r['stop'],r['side']))
    tr.sort(key=lambda x:x[1]); obi={}
    for t in tr: obi.setdefault(t[1],[]).append(t)
    for RISK in RISKS:
        eq=START; mu=0.0; op=[]; fil=0; skip=0; stops=0; exits=0; wins=0; lost=0
        eqarr=np.zeros(len(grid))
        def close_pnl(o,pxo):
            p,en,nom,st,side=o[1],o[2],o[3],o[4],o[5]
            return nom*(pxo-en)/en if side!='s' else nom*(en-pxo)/en
        for i in range(len(grid)):
            keep=[]
            for o in op:
                # o = (i1, pair, entry, nom, stop, side)
                if i>=o[0]:
                    pxo=pxg[o[1]][i]
                    pnl=close_pnl(o,pxo)
                    eq+=pnl; wins+=pnl>0; lost+=pnl<0
                    mu-=o[3]/LEV; exits+=1
                else:
                    keep.append(o)
            newkeep=[]
            for o in keep:
                oi1,p,en,nom,st,side=o
                hit = pxg[p][i]>=st if side=='s' else pxg[p][i]<=st
                if hit:
                    if side=='s': pnl=nom*(en-st)/en
                    else: pnl=nom*(st-en)/en
                    eq+=pnl; wins+=pnl>0; lost+=pnl<0
                    mu-=nom/LEV; stops+=1
                else:
                    newkeep.append(o)
            op=newkeep
            for t in obi.get(i,[]):
                p,i0,i1,en,st,side=t
                if i1<=i or en<=0: continue
                sd=abs(st-en)/en
                if sd<=0: continue
                nom=START*RISK/sd
                if mu+nom/LEV>eq: skip+=1; continue
                mu+=nom/LEV; op.append((i1,p,en,nom,st,side)); fil+=1
            pnl=0.0
            for o in op:
                p,en,nom,st,side=o[1],o[2],o[3],o[4],o[5]
                pxo=pxg[p][i]
                pnl+= nom*(pxo-en)/en if side!='s' else nom*(en-pxo)/en
            eqarr[i]=eq+pnl
        peak=np.maximum.accumulate(eqarr)
        dd=((eqarr-peak)/peak).min()
        ret=(eqarr[-1]/eqarr[0]-1)*100
        print(f'X={X} rat={RAT} L={L} ent={ENTRY} {y} RISK={RISK}: events={len(df)} filled={fil} gate_skip={skip} stops={stops} exits={exits} WR={wins/(wins+lost)*100:.1f}% ret={ret:+.1f}% MaxDD={dd*100:.2f}%')

if __name__=='__main__':
    RISKS=([float(a) for a in sys.argv[1].split(',')] if len(sys.argv)>1 and ',' in sys.argv[1]
           else ([float(sys.argv[1])] if len(sys.argv)>1 else [0.01]))
    run_year(YEAR, RISKS)
