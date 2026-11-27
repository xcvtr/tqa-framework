#!/usr/bin/env python3
"""Стратегия VARIANT 2: ЛОВИТЬ ОТКАТ (шорт) после огромного up-импульса.

Правильная постановка (по уточнению пользователя):
Огромный up-импульс (зигзаг 15м, rat>=5, топ1/сессия) -> пик.
После пика цена в 70-98% случаев идёт ВНИЗ (откат). ЭТО и ловим:
вход SHORT на откате, прибыль = движение вниз.

Исполнение (по пользователю): СЕТКА лимиток + отмена несработавших.
Для шорта: sell-limit лимитки на уровнях от пика вниз; при сработке первой
остальные отменяются. НО для ловли отката логичнее: enter на подтверждённом
обратном движении (>=2 закрытий вниз от пика) - тогда не ждём зигзаг-подтверждение,
а ловим самое начало отката.

ТЕЙК: малая глубина отката depth={0.2,0.3,0.382,0.5}*move ниже пика (движение вниз).
СТОП: широкий - за пик импульса (peak + s*ATR) или за локальный максимум после входа.
ГОРИЗОНТ: W баров.

Прибыль шорт: (entry - exit)/entry.
Метрики по закрытым сделкам. PYTHONHASHSEED=0.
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
ENTRY=['rev2','rev3']  # rev2: шорт при 2 закрытиях подряд вниз от пика; rev3: 3 закрытия
CACHE='ampl_boost/_m1cache'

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
            if YEAR not in years:  # кеш от другого года — перезагрузить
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
    """Пик up-импульса: max high после начала; конец = nrev закрытий подряд вниз."""
    h,c=df['h'].values,df['c'].values
    peak_i=i1; down=0
    for j in range(i1+1, len(c)):
        if h[j]>=h[peak_i]: peak_i=j
        if c[j]<c[j-1]: down+=1
        else: down=0
        if down>=nrev and peak_i<j:
            return peak_i, j
    return None,None

def run(df, depths, satr_vals, entry_modes, point, spr_pct):
    h,l,c,a=df['h'].values,df['l'].values,df['c'].values,atr_arr(df)
    n=len(c)
    imp=find_impulses(df)
    rows=[]
    for _,r in imp.iterrows():
        if int(r['dir'])!=1: continue
        i1=int(r['i1']); mv=float(r['move']); a0=float(r['atr'])
        for em in entry_modes:
            peak_i, end_j = find_peak_up(df, i1, int(em[-1]))
            if peak_i is None or end_j is None: continue
            pt=float(h[peak_i])
            if pt<=0 or not np.isfinite(pt): continue
            move=pt-float(l[i1])
            if move<=0 or not np.isfinite(move): continue
            for sa in satr_vals:
                a_ent = a[end_j] if np.isfinite(a[end_j]) and a[end_j]>0 else a0
                # вход по ЦЕНЕ бара, где подтвердилось обратное движение (не по пику!)
                entry=float(c[end_j])
                stop=entry + sa*a_ent
                for dep in depths:
                    tp=entry-dep*move  # тейк от точки ВХОДА вниз (дальнейший ход отката)
                    k=end_j
                    exit_=None; rsn=None
                    for j in range(k+1, min(k+1+W, n)):
                        if l[j]<=tp:
                            exit_=tp; rsn='take'; kx=j; break
                        if h[j]>=stop:
                            exit_=max(stop, h[j]); rsn='stop'; kx=j; break
                    if exit_ is None:
                        kx=min(k+1+W, n-1); exit_=c[kx]; rsn='horizon'
                    gross=(entry-exit_)/entry*100.0
                    rows.append((em,sa,dep,mv,gross,rsn,spr_pct))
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
        allres+=run(df, DEPTHS, STOP_ATR, ENTRY, point, spr_pct)
        print(f'[{p}] {time.time()-t0:.0f}s',flush=True)
    cols=['entry','satr','depth','move','gross','rsn','spr']
    out=pd.DataFrame(allres,columns=cols)
    out.to_csv(f'grid_v2_out_{YEAR}.csv',index=False)
    # нет: спред уж�� в кол��нке spr, net = gross - spr (round-trip)
    for (em,sa,dep),g in out.groupby(['entry','satr','depth']):
        net_med=float((g.gross-g.spr).median())
        w=float((g.gross>0).mean())
        s=float((g.gross<0).mean())
        print(f"entry={em} stop={sa}*ATR depth={dep}: n={len(g)} gross_med={g.gross.median():+.4f}% net_med={net_med:+.4f}% "
              f"WR={100*w:.0f}% los={100*s:.0f}% stop={100*(g.rsn=='stop').mean():.0f}% take={100*(g.rsn=='take').mean():.0f}%")

if __name__=='__main__':
    main()
