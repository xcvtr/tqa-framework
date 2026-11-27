#!/usr/bin/env python3
"""VARIANT 3 — расширение v2 (шорт в откат после up-импульса, 15m).

Новые оси против v2:
  A) ВХОД sell-limit ниже пика: ждём когда откат дойдёт до УРОВНЯ peak - r*move
     (r = max_r), и шортим ОТ этого уровня. Против v2, где вход на n закрытий вниз.
     Входы: rev2, rev3 (как v2), lim0.10, lim0.20, lim0.382
  B) СЕССИЯ входа: all | not0 (sess1+sess2) | only2  — фильтр по сессии пика импульса.

Остальное как v2: 41 пара, 15m, PIVOT=3 rat>=5 топ1/сессия, ATR14,
take = entry - depth*move, stop = entry + sa*ATR, W=96 баров.
net = gross - spread.
Оценка: медианный и средний net по конфигам, IS(2025) -> OOS(2026).
PYTHONHASHSEED=0.
"""
import sys, os, time, json, pickle
import numpy as np
import pandas as pd

sys.path.insert(0, '/home/user/projects/tqa-f')
from strategies.trend_sma.data_provider import load_ticker_bars
from tqa_f.data.forex_specs import SPECS as SPECS_CANON

PAIRS = ['eurusd','gbpusd','usdjpy','usdchf','usdcad','audusd','nzdusd','audcad','audnzd','audjpy',
         'gbpnzd','audchf','euraud','chfjpy','eurgbp','eurchf','eurjpy','eurnzd','eurcad','eurnok',
         'gbpaud','gbpcad','gbpchf','gbpjpy','usdnok','usdzar','usdrub','eurrub','usdmxn','usddkk',
         'eurdkk','usdsek','eursek','cnyrub','tryrub','usdcny','eurcny','usdtry','eurtry','usdsgd','usdils']
SPECS = json.load(open('/home/user/projects/tqa-f/research/h6-fibretr/alfaspecs/ALFA_parsed.json'))
YEAR = int(os.environ.get('PRES_YEAR', '2025'))
PIVOT=3; MIN_RAT=5.0; ATR_N=14; W=96
DEPTHS=[0.2,0.3,0.382,0.5]
STOP_ATR=[0.5,1.0,2.0]
MAX_R=[0.10,0.20,0.382]
SESS_FILTERS=['all','not0','only2']
ENTRY_REV=['rev2','rev3']
CACHE='ampl_boost/_m1cache'
OUTFILE='grid_v3_out_%d.csv'

def canon_point(p):
    s=SPECS_CANON.get(p); return s[1] if s else None

def get_spread_pct(p, median_px):
    point=canon_point(p) or SPECS.get(p,{}).get('point')
    sp_pts=SPECS.get(p,{}).get('spread_pts'); sp_pct=SPECS.get(p,{}).get('spread_pct')
    if sp_pct: return float(sp_pct)
    if sp_pts and point: return float(sp_pts*point)/median_px*100.0
    if sp_pts: return sp_pts*0.0001/max(median_px,1e-9)*100.0
    return 0.0

def load_bars(p):
    fp=f'{CACHE}/{p}_m1.pkl'
    if os.path.exists(fp):
        try:
            bars=pickle.load(open(fp,'rb'))
            years={b['ts'].year for b in bars}
            if YEAR not in years:
                bars=load_ticker_bars(p, f'{YEAR-1}-01-01', f'{YEAR+1}-01-01')
                os.makedirs(CACHE, exist_ok=True); pickle.dump(bars, open(fp,'wb'))
        except Exception:
            bars=load_ticker_bars(p, f'{YEAR-1}-01-01', f'{YEAR+1}-01-01')
            os.makedirs(CACHE, exist_ok=True); pickle.dump(bars, open(fp,'wb'))
    else:
        bars=load_ticker_bars(p, f'{YEAR-1}-01-01', f'{YEAR+1}-01-01')
        os.makedirs(CACHE, exist_ok=True); pickle.dump(bars, open(fp,'wb'))
    return [b for b in bars if b['ts'].year==YEAR]

def resample(bars):
    df=pd.DataFrame([{'ts':b['ts'],'o':b['opn'],'h':b['hi'],'l':b['lo'],'c':b['prc']} for b in bars]).set_index('ts')
    return pd.DataFrame({'o':df['o'].resample('15min').first().dropna(),
                         'h':df['h'].resample('15min').max().dropna(),
                         'l':df['l'].resample('15min').min().dropna(),
                         'c':df['c'].resample('15min').last().dropna()}).dropna()

def atr_arr(df):
    tr=np.maximum(df['h']-df['l'], np.maximum((df['h']-df['c'].shift(1)).abs(),(df['l']-df['c'].shift(1)).abs()))
    return tr.ewm(alpha=1/ATR_N,adjust=False).mean().values

def find_impulses(df):
    h,l,c,a=df['h'].values,df['l'].values,df['c'].values,atr_arr(df)
    n=len(c); L=PIVOT
    ph=[i for i in range(L,n-L) if h[i]==h[i-L:i+L+1].max() and h[i]>h[i-1]]
    pl=[i for i in range(L,n-L) if l[i]==l[i-L:i+L+1].min() and l[i]<l[i-1]]
    piv=sorted(ph+pl)
    idx=df.index; imp=[]
    for k in range(len(piv)-1):
        i0,i1=piv[k],piv[k+1]
        rng=h[i0:i1+1].max()-l[i0:i1+1].min(); a0=a[i0]
        if not np.isfinite(a0) or a0<=0 or rng/a0<MIN_RAT: continue
        d=1 if c[i1]>c[i0] else -1
        imp.append((idx[i1],rng,a0,rng/a0,d,i1))
    imp=pd.DataFrame(imp,columns=['t','move','atr','rat','dir','i1'])
    imp['sess']=np.where(imp['t'].dt.hour<8,0,np.where(imp['t'].dt.hour<13,1,2))
    imp['date']=imp['t'].dt.date
    return imp.loc[imp.groupby(['date','sess'])['rat'].idxmax()].reset_index(drop=True)

def find_peak_up(df, i1, nrev):
    h,c=df['h'].values,df['c'].values
    peak_i=i1; down=0
    for j in range(i1+1, len(c)):
        if h[j]>=h[peak_i]: peak_i=j
        if c[j]<c[j-1]: down+=1
        else: down=0
        if down>=nrev and peak_i<j:
            return peak_i, j
    return None,None

def run(df, satr_vals, depth_vals, r_vals, entry_rev, sess_filters, point, spr_pct, pair):
    h,l,c,a=df['h'].values,df['l'].values,df['c'].values,atr_arr(df)
    n=len(c); tsarr=df.index
    imp=find_impulses(df)
    rows=[]
    for _,r in imp.iterrows():
        if int(r['dir'])!=1: continue
        i1=int(r['i1']); mv=float(r['move']); a0=float(r['atr'])
        isess=int(r['sess'])
        # B: фильтр сессии входа — по сессии пика импульса
        candidates=[]
        if 'all' in sess_filters: candidates.append('all')
        if isess==1 or isess==2:
            if 'not0' in sess_filters: candidates.append('not0')
        if isess==2:
            if 'only2' in sess_filters: candidates.append('only2')
        if not candidates: continue
        # базовый конфиг через rev (для rev2/rev3 entry)
        revres={}
        for em in entry_rev:
            peak_i, end_j = find_peak_up(df, i1, int(em[-1]))
            if peak_i is None or end_j is None: continue
            pt=float(h[peak_i]); move=pt-float(l[i1])
            if pt<=0 or move<=0 or not np.isfinite(pt): continue
            a_ent = a[end_j] if np.isfinite(a[end_j]) and a[end_j]>0 else a0
            entry=float(c[end_j])
            revres[em]=(peak_i,end_j,pt,move,a_ent,entry)
        for sfn in candidates:
            mask_tag=sfn
            # --- rev-входы ---
            for em in entry_rev:
                if em not in revres: continue
                peak_i,end_j,pt,move,a_ent,entry=revres[em]
                for sa in satr_vals:
                    stop=entry+sa*a_ent
                    for dep in depth_vals:
                        tp=entry-dep*move
                        k=end_j; exit_=None; rsn=None; j_exit=k
                        for j in range(k+1, min(k+1+W, n)):
                            if l[j]<=tp: exit_=tp; rsn='take'; j_exit=j; break
                            if h[j]>=stop: exit_=max(stop,h[j]); rsn='stop'; j_exit=j; break
                        if exit_ is None:
                            kx=min(k+1+W, n-1); exit_=c[kx]; rsn='horizon'; j_exit=kx
                        gross=(entry-exit_)/entry*100.0
                        rows.append((pair,str(tsarr[k]),em,mask_tag,sa,dep,'rev',0.0,mv,gross,rsn,spr_pct,entry,stop,tp,str(tsarr[j_exit])))
            # --- lim-входы (sell-limit ниже пика) ---
            peak_i,end_j = find_peak_up(df, i1, 2)  # быстрый пик для lim
            if peak_i is not None and end_j is not None:
                pt=float(h[peak_i]); move=pt-float(l[i1])
                if pt>0 and move>0 and np.isfinite(pt):
                    for rr in r_vals:
                        lev=pt-rr*move               # лимитка на глубине отката
                        # ищем КОСВЕНИЕ уровня (l[j]<=lev) ПОСЛЕ фиксации пика (end_j)
                        found=False; j0=None
                        for j in range(end_j, min(end_j+1+W, n)):
                            if l[j]<=lev:
                                found=True; j0=j; break
                        if not found: continue
                        entry=lev   # исполнение по лимитке
                        a_ent = a[j0] if np.isfinite(a[j0]) and a[j0]>0 else a0
                        for sa in satr_vals:
                            stop=entry+sa*a_ent
                            for dep in depth_vals:
                                tp=entry-dep*move
                                k=j0; exit_=None; rsn=None; j_exit=k
                                for j in range(k+1, min(k+1+W, n)):
                                    if l[j]<=tp: exit_=tp; rsn='take'; j_exit=j; break
                                    if h[j]>=stop: exit_=max(stop,h[j]); rsn='stop'; j_exit=j; break
                                if exit_ is None:
                                    kx=min(k+1+W, n-1); exit_=c[kx]; rsn='horizon'; j_exit=kx
                                gross=(entry-exit_)/entry*100.0
                                rows.append((pair,str(tsarr[j0]),f'lim{rr:.2f}'.replace('0.','0_'),mask_tag,sa,dep,'lim',rr,mv,gross,rsn,spr_pct,entry,stop,tp,str(tsarr[j_exit])))
    return rows

def main():
    only=os.environ.get('PRES_PAIRS')
    plist=[x.strip() for x in only.split(',')] if only else PAIRS
    allres=[]
    for p in plist:
        t0=time.time(); bars=load_bars(p)
        if not bars: continue
        df=resample(bars)
        point=canon_point(p) or SPECS.get(p,{}).get('point') or 1e-4
        spr_pct=get_spread_pct(p, float(df['c'].median()))
        allres+=run(df, STOP_ATR, DEPTHS, MAX_R, ENTRY_REV, SESS_FILTERS, point, spr_pct, p)
        print(f'[{p}] {time.time()-t0:.0f}s',flush=True)
    cols=['pair','ts','entry','mask','satr','depth','emode','maxr','move','gross','rsn','spr','lev','stop','tp','ts_exit']
    out=pd.DataFrame(allres,columns=cols)
    out.to_csv(OUTFILE%YEAR,index=False)
    print('\n=== топ по net_med (net=gross-spr) ===',flush=True)
    out['net']=out.gross-out.spr
    rows=[]
    for k,g in out.groupby(['entry','mask','satr','depth']):
        rows.append((k, len(g), float(g.net.median()), float(g.net.mean()), 100*(g.net>0).mean(),
                     100*(g.rsn=='stop').mean(), 100*(g.rsn=='take').mean()))
    rows.sort(key=lambda x:-x[2])
    for k,n,nm,nmn,wr,st,tk in rows[:15]:
        print(f"{k} n={n} net_med={nm:+.4f} net_mean={nmn:+.4f} WR={wr:.0f}% stop={st:.0f}% take={tk:.0f}%",flush=True)

if __name__=='__main__':
    main()