#!/usr/bin/env python3
"""Per-ticker свип grid_v3_causal по всем тикерам AlfaForex (CH forex.bars).

Правильная версия: 
- данные грузим напрямую load_ticker_bars(2024..2027), НЕ load_bars (тот режет по YEAR).
- MTM честный, каждый тикер отдельно, short+long вместе (side в кортеже).
- фильтры move>=THR*ATR и стоп>=5*спред.
- на тикер выбирается конфиг (ename,mask,satr,depth) по IS net_median (как в каноне).

Запуск: python3 per_ticker_sweep.py [thr] [risk] [pairs.txt|-]
"""
import sys, os, time, json, pickle
import numpy as np
import pandas as pd

BASE='/home/user/projects/tqa-f/research/h6-fibretr/'
sys.path.insert(0, BASE)
sys.path.insert(0, '/home/user/projects/tqa-f')
from strategies.trend_sma.data_provider import load_ticker_bars
from grid_v3_causal import resample, atr_arr, find_impulses_causal, get_spread_pct

THR=float(sys.argv[1]) if len(sys.argv)>1 else 3.0
RISK=float(sys.argv[2]) if len(sys.argv)>2 else 0.01
LEV=40.0; START=100000.0
DEPTHS=[0.2,0.3,0.382,0.5]
STOP_ATR=[0.5,1.0,2.0]
MAX_R=[0.10,0.20,0.382]
SESS_FILTERS=['all','not0','only2']
W=96
CACHE=BASE+'ampl_boost/_m1cache'
OUTCSV='/home/user/projects/tqa-f/research/grid-pullback/per_ticker_results.csv'

SPECS=json.load(open(BASE+'alfaspecs/ALFA_parsed.json'))
A_MT5=json.load(open(BASE+'alfaspecs/alfa_mt5_all.json'))
for k,v in A_MT5.items():
    key=k.lower().replace('#','')
    e=SPECS.setdefault(key,{})
    e.setdefault('point',v.get('point'))
    if v.get('spread_pt') and v.get('point'):
        e['spread_pts']=v['spread_pt']

import grid_v3_causal as gcanon
def spread_pct(p, med_px):
    gcanon.SPECS=SPECS
    return get_spread_pct(p, med_px)

def load_bars_full(p):
    fp=f'{CACHE}/{p}_m1.pkl'
    if os.path.exists(fp):
        try:
            bars=pickle.load(open(fp,'rb'))
            ys={b['ts'].year for b in bars}
            if 2024 in ys and 2026 in ys:
                return bars
        except Exception: pass
    bars=load_ticker_bars(p,'2024-01-01','2027-01-01')
    os.makedirs(CACHE,exist_ok=True); pickle.dump(bars,open(fp,'wb'))
    return bars

def gen_trades(df):
    h,l,c,a=df['h'].values,df['l'].values,df['c'].values,atr_arr(df)
    n=len(c); tsarr=df.index
    imp=find_impulses_causal(df)
    rows=[]
    for _,r in imp.iterrows():
        side=int(r['dir']); a0=float(r['atr'])
        isess=int(r['sess'])
        cand=[]
        if 'all' in SESS_FILTERS: cand.append('all')
        if isess in (1,2):
            if 'not0' in SESS_FILTERS: cand.append('not0')
        if isess==2:
            if 'only2' in SESS_FILTERS: cand.append('only2')
        if not cand: continue
        i1=int(r['i1']); peak_i=int(r['peak_i']); end_j=int(r['end_j'])
        if side==1:
            pt=float(h[peak_i]); move=pt-float(l[i1])
            if pt<=0 or move<=0 or not np.isfinite(pt): continue
            for rr in MAX_R:
                lev=pt-rr*move
                j0=None
                for j in range(end_j,min(end_j+1+W,n)):
                    if l[j]<=lev: j0=j; break
                if j0 is None: continue
                a_ent=a[j0] if np.isfinite(a[j0]) and a[j0]>0 else a0
                for sa in STOP_ATR:
                    stop=lev+sa*a_ent
                    for dep in DEPTHS:
                        tp=lev-dep*move
                        for sfn in cand:
                            k=j0; exit_=None; rsn=None; jx=k
                            for j in range(k+1,min(k+1+W,n)):
                                if l[j]<=tp: exit_=tp; rsn='take'; jx=j; break
                                if h[j]>=stop: exit_=stop; rsn='stop'; jx=j; break
                            if exit_ is None:
                                kx=min(k+1+W,n-1); exit_=c[kx]; rsn='horizon'; jx=kx
                            yr=int(tsarr[j0].year)
                            if yr not in (2025,2026): continue
                            rows.append(dict(ts0=tsarr[j0],ts1=tsarr[jx],lev=lev,ex=exit_,rsn=rsn,
                                move=move,a_ent=a_ent,yr=yr,stop=stop,tp=tp,sa=sa,dep=dep,
                                ename='lim%d'%int(rr*100),sfn=sfn,side='s'))
        else:
            pt=float(l[peak_i]); move=pt-float(h[i1])
            if pt<=0 or move>=0 or not np.isfinite(pt): continue
            mv2=abs(move)
            for rr in MAX_R:
                lev=pt-rr*move
                j0=None
                for j in range(end_j,min(end_j+1+W,n)):
                    if h[j]>=lev: j0=j; break
                if j0 is None: continue
                a_ent=a[j0] if np.isfinite(a[j0]) and a[j0]>0 else a0
                for sa in STOP_ATR:
                    stop=lev-sa*a_ent
                    for dep in DEPTHS:
                        tp=lev+dep*mv2
                        for sfn in cand:
                            k=j0; exit_=None; rsn=None; jx=k
                            for j in range(k+1,min(k+1+W,n)):
                                if h[j]>=tp: exit_=tp; rsn='take'; jx=j; break
                                if l[j]<=stop: exit_=stop; rsn='stop'; jx=j; break
                            if exit_ is None:
                                kx=min(k+1+W,n-1); exit_=c[kx]; rsn='horizon'; jx=kx
                            yr=int(tsarr[j0].year)
                            if yr not in (2025,2026): continue
                            rows.append(dict(ts0=tsarr[j0],ts1=tsarr[jx],lev=lev,ex=exit_,rsn=rsn,
                                move=mv2,a_ent=a_ent,yr=yr,stop=stop,tp=tp,sa=sa,dep=dep,
                                ename='lim%d'%int(rr*100),sfn=sfn,side='l'))
    return rows

def net_of(t,sp):
    if t['side']=='s': return (t['lev']-t['ex'])/t['lev']*100.0 - sp
    return (t['ex']-t['lev'])/t['lev']*100.0 - sp

def pick_cfg(rows,sp):
    dfn=pd.DataFrame([(t['ename'],t['sfn'],t['sa'],t['dep'],t['yr'],net_of(t,sp))
        for t in rows],columns=['e','m','sa','dep','yr','net'])
    isd=dfn[dfn.yr==2025]
    if isd.empty: return None
    best=None
    for k,g in isd.groupby(['e','m','sa','dep']):
        if len(g)<30: continue
        nm=float(g.net.median())
        if nm<=0: continue
        if best is None or nm>best[1]: best=(k,nm,len(g))
    if best is None:
        return None
    return best[0]

def mtm_pair(tr,m1_ts,m1_px,swap_l=0.0,swap_s=0.0):
    if not tr: return 0.0,0.0,0,0.0
    tmin=min(t[0] for t in tr); tmax=max(t[1] for t in tr)
    slc=(m1_ts>=tmin)&(m1_ts<=tmax)
    grid=m1_ts[slc]
    if len(grid)<4: return 0.0,0.0,0,0.0
    pxx=m1_px[slc]
    days=grid.astype('datetime64[D]')  # смена суток => ролловер
    tri=[]
    for t in tr:
        ts0,ts1,en,ex,spr,sd,side=t
        i0=int(np.searchsorted(grid,ts0,side='left'))
        i1=int(np.searchsorted(grid,ts1,side='right'))-1
        if i1<0: i1=0
        tri.append((i0,i1,en,ex,spr,sd,side))
    tri=[t for t in tri if 0<=t[0]<t[1]<len(grid)]
    if not tri: return 0.0,0.0,0,0.0
    tri.sort(key=lambda x:x[0])
    ob={}
    for t in tri: ob.setdefault(t[0],[]).append(t)
    eq=float(START); mu=0.0; op=[]; fil=0; skip=0
    eqarr=np.zeros(len(grid))
    for i in range(len(grid)):
        # своп: пересечение суток — начислить для всех открытых
        if i>0 and days[i]>days[i-1]:
            for o in op:
                en,ex,spr,nom,side=o[1:]
                sf=swap_l if side=='s' else swap_s
                eq-=nom*sf/100.0
        keep=[]
        for o in op:
            if i>=o[0]:
                en,ex,spr,nom,side=o[1:]
                eq+=(en-ex)/en*nom if side=='s' else (ex-en)/en*nom
                eq-=nom*spr/100.0; mu-=nom/LEV
            else: keep.append(o)
        op=keep
        for t in ob.get(i,[]):
            i0,i1,en,ex,spr,sd,side=t
            if sd<=0 or en<=0: continue
            nom=START*RISK/(sd/en)
            if mu+nom/LEV>eq: skip+=1; continue
            mu+=nom/LEV; fil+=1; op.append((i1,en,ex,spr,nom,side))
        pnl=0.0
        for o in op:
            en,ex,spr,nom,side=o[1:]
            pnl+=(en-pxx[i])/en*nom-nom*spr/100.0 if side=='s' else (pxx[i]-en)/en*nom-nom*spr/100.0
        eqarr[i]=eq+pnl
    peak=np.maximum.accumulate(eqarr)
    dd=float(((eqarr-peak)/peak).min())
    ret=float((eqarr[-1]/eqarr[0]-1)*100)
    return ret,dd,fil,skip

def run_ticker(p):
    bars=load_bars_full(p)
    if not bars or len(bars)<5000: return None,'NODATA'
    df=resample(bars)
    if df.empty: return None,'NOIMP'
    sp=spread_pct(p,float(df['c'].median()) if len(df['c']) else 1.0)
    m1_ts=np.array([b['ts'] for b in bars],dtype='datetime64[ns]')
    m1_px=np.array([b['prc'] for b in bars],dtype=float)
    rows=gen_trades(df)
    if not rows: return None,'NOTR'
    cfg=pick_cfg(rows,sp)
    if cfg is None: return None,'NOCFG'
    sel=[t for t in rows if (t['ename'],t['sfn'],t['sa'],t['dep'])==cfg
         and t['move']>=THR*t['a_ent'] and abs(t['stop']-t['lev'])/t['lev']>=5*sp/100
         and t['lev']>0 and abs(t['stop']-t['lev'])>0]
    if not sel: return None,'NOFILT'
    t25=[(t['ts0'].to_datetime64(),t['ts1'].to_datetime64(),t['lev'],t['ex'],sp,
          abs(t['stop']-t['lev']),t['side']) for t in sel if t['yr']==2025]
    t26=[(t['ts0'].to_datetime64(),t['ts1'].to_datetime64(),t['lev'],t['ex'],sp,
          abs(t['stop']-t['lev']),t['side']) for t in sel if t['yr']==2026]
    m25=m1_ts[(m1_ts>=np.datetime64('2025-01-01'))&(m1_ts<np.datetime64('2026-01-01'))]
    p25=m1_px[(m1_ts>=np.datetime64('2025-01-01'))&(m1_ts<np.datetime64('2026-01-01'))]
    m26=m1_ts[(m1_ts>=np.datetime64('2026-01-01'))&(m1_ts<np.datetime64('2027-01-01'))]
    p26=m1_px[(m1_ts>=np.datetime64('2026-01-01'))&(m1_ts<np.datetime64('2027-01-01'))]
    swap_l=swap_s=0.0
    pe=SPECS.get(p,{})
    pt_=pe.get('point')
    if pt_:
        ent=float(df['c'].median()) if len(df) else 1.0  # номинал за ночь в % к цене
        swap_l=float(pe.get('swap_l') or 0.0)*pt_/max(ent,1e-9)*100.0
        swap_s=float(pe.get('swap_s') or 0.0)*pt_/max(ent,1e-9)*100.0
    r25=mtm_pair(t25,m25,p25,swap_l,swap_s); r26=mtm_pair(t26,m26,p26,swap_l,swap_s)
    return dict(pair=p,st='OK',cfg='|'.join(map(str,cfg)),n25=len(t25),n26=len(t26),
        r25=round(r25[0],2),dd25=round(r25[1],4),r26=round(r26[0],2),dd26=round(r26[1],4),spr=sp),'OK'

def main():
    only=sys.argv[3] if len(sys.argv)>3 else '-'
    if only=='-':
        pairs=sorted(x.strip() for x in os.popen(
            "clickhouse-client -h 10.0.0.60 -d forex --query \"SELECT symbol FROM bars GROUP BY symbol\" 2>/dev/null"))
        pairs=[p for p in pairs if p]
    else:
        pairs=[x.strip() for x in open(only) if x.strip()]
    out=[]
    for p in pairs:
        t0=time.time()
        try:
            res,st=run_ticker(p)
        except Exception as e:
            res=None; st='ERR:'+str(e)[:50]
        if res: out.append(res)
        else: out.append(dict(pair=p,st=st,cfg='',n25=0,n26=0,r25=0,dd25=0,r26=0,dd26=0,spr=0))
        print(f'[{p}] {time.time()-t0:.0f}s {st}',flush=True)
    df=pd.DataFrame(out)
    df.to_csv(OUTCSV,index=False)
    def show(df,asc=False):
        if df.empty:
            print('  (нет)'); return
        print(df.sort_values('r26',ascending=asc)[['pair','n25','r25','dd25','n26','r26','dd26','cfg','spr']].to_string(index=False))
    norm=df[(df.st=='OK')&(df.r26>0)]
    lose=df[(~((df.st=='OK')&(df.r26>0)))]
    print('\n=== НОРМАЛЬНЫЕ (OOS ret>0): %d ==='%len(norm)); show(norm)
    print('\n=== СЛИВНЫЕ/МУСОР (OOS ret<=0 или нет сделок): %d ==='%len(lose)); show(lose,asc=True)
    if not df[df.st=='OK'].empty:
        print('\nМедиана OOS ret (OK):', round(float(df[df.st=='OK'].r26.median()),2),'%')

if __name__=='__main__':
    main()
