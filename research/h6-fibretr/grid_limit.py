#!/usr/bin/env python3
"""Стратегия GRID-LIMIT: сетка buy-limit по тренду после огромного up-импульса.

Модель (детерминированная, каузальная):
1. Огромный up-импульс: зигзаг 15м, rat>=5, топ1/сессия.
2. КОНЕЦ импульса определяется "обратным движением": с момента up-пика цена
   делает мини-разворот (>=2 закрытий подряд ниже prev close). Пик = max high
   предшествующих up-баров.
3. Сетка лимиток buy НИЖЕ пика: {f0..f1} * move. Первая сработавшая лимитка =
   точка входа (цена коснулась уровня), остальные отменяются.
   Замечание: при движении вниз исполняется верхняя из пройденных, т.е. вход на
   локальном минимуме отката.
4. Выход: ТЕЙК из параметров (варианты ниже), СТОП = entry - s*ATR(after), горизонт W.
   Добавить не забыть уровни buy-limit перекрывают не более min_gap.

Тейк-варианты (take):
  'break'   пробой пика импульса
  'n_ATR'   entry + n*ATR
  'frac'    entry + f_frac*move (доля продолжения)
  'horizon' только горизонт
Параметры свипа ниже. PYTHONHASHSEED=0.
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
GRID=[0.2,0.3,0.382,0.5,0.618,0.786]
CVALS={'TAKE':['break','n_ATR','frac','horizon'], 'N_ATR':[1.0,2.0], 'FFRAC':[0.2,0.5], 'S_ATR':[1.0,2.0]}
CACHE='ampl_boost/_m1cache'

def canon_point(p):
    s=SPECS_CANON.get(p); return s[1] if s else None

def get_spread_pct(p, median_px):
    point=canon_point(p) or SPECS.get(p,{}).get('point')
    sp_pts=SPECS.get(p,{}).get('spread_pts'); sp_pct=SPECS.get(p,{}).get('spread_pct')
    if sp_pct: return float(sp_pct)
    if sp_pts and point: return float(sp_pts*point)/median_px*100.0
    if sp_pts:
        # оценка тика по данным попадает в вызывающей фн
        return sp_pts*0.0001/max(median_px,1e-9)*100.0  # дефолт 0.0001 pt; уточняется
    return 0.0

def load_bars(p):
    fp=f'{CACHE}/{p}_m1.pkl'
    if os.path.exists(fp):
        try:
            bars=pickle.load(open(fp,'rb'))
            years={b['ts'].year for b in bars}
            if YEAR not in years:
                bars=load_ticker_bars(p, f'{YEAR-1}-01-01', f'{YEAR+1}-01-01')
                os.makedirs(CACHE, exist_ok=True)
                pickle.dump(bars, open(fp,'wb'))
        except Exception:
            bars=load_ticker_bars(p, f'{YEAR-1}-01-01', f'{YEAR+1}-01-01')
            os.makedirs(CACHE, exist_ok=True)
            pickle.dump(bars, open(fp,'wb'))
    else:
        bars=load_ticker_bars(p, f'{YEAR-1}-01-01', f'{YEAR+1}-01-01')
        os.makedirs(CACHE, exist_ok=True)
        pickle.dump(bars, open(fp,'wb'))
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
    """.: возвращает список up-импульсов (rat>=5), вершина ipeak с high ep, move."""
    h,l,c,a=df['h'].values,df['l'].values,df['c'].values,atr_arr(df)
    n=len(c); L=PIVOT
    ph=[i for i in range(L,n-L) if h[i]==h[i-L:i+L+1].max() and h[i]>h[i-1]]
    pl=[i for i in range(L,n-L) if l[i]==l[i-L:i+L+1].min() and l[i]<l[i-1]]
    piv=sorted(ph+pl)
    imp=[]
    idx=df.index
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

def find_end_up(df, ipk):
    """Конец up-импульса = обратное движение: >=2 закрытий подряд вниз от пика.
    ipk: индекс лоу начала импульса; ищем пик и первые 2 down-бара.
    """
    h,l,c=df['h'].values,df['l'].values,df['c'].values
    # пик = max high от ipk до бара с 2 подряд down
    down=0; peak_i=ipk
    for j in range(ipk+1, len(c)):
        if h[j]>h[peak_i]: peak_i=j
        if c[j]<c[j-1]: down+=1
        else: down=0
        if down>=2:
            return peak_i, j
    return None,None

def run_sweep(df, take_vals, n_atr_vals, frac_vals, s_atr_vals, point):
    h,l,c,a=df['h'].values,df['l'].values,df['c'].values,atr_arr(df)
    n=len(c); idx=df.index
    imp=find_impulses(df)
    results=[]
    for _,r in imp.iterrows():
        if int(r['dir'])!=1: continue   # только up-импульсы для сетки buy
        i1=int(r['i1']); mv=float(r['move']); a0=float(r['atr'])
        peak_i, end_j = find_end_up(df, i1)
        if peak_i is None or end_j is None: continue
        pt=float(h[peak_i]); move=float(h[peak_i]-l[i1])
        if move<=0 or not np.isfinite(move): continue
        # строим сетку от пика вниз
        for tk in take_vals:
          for na in n_atr_vals:
           for ff in frac_vals:
            for sa in s_atr_vals:
                entry=None; k=None; fx=0
                # сетка buy-limit вниз от пика. При движении вниз исполняется
                # ПЕРВАЯ (самая верхняя/мелкая) пройденная лимитка: мин глубина
                # из достигнутых к моменту первого касания. Идём по барам, на
                # каждом баре определяем минимальную достигнутую глубину.
                hit=False
                for j in range(end_j+1, n):
                    # какие уровни пробиты low этого бара?
                    lows=[(pt-f*move,f) for f in GRID if l[j]<=pt-f*move+1e-12]
                    if lows:
                        # исполняется САМАЯ верхняя из пробитых = максимальный уровень = мин f
                        L,f=max(lows, key=lambda x:x[0])
                        entry=L; k=j; fx=f; hit=True; break
                if not hit or k is None:
                    continue  # не сработало в окне
                # стоп: entry - sa*ATR (ATR в момент входа = a[k]) or фикс на a0? берём a0 для единообразия? используем a[k-1]
                a_ent = a[k-1] if k-1>=0 else a0
                if not np.isfinite(a_ent) or a_ent<=0: a_ent=a0
                stop=entry - sa*a_ent
                exit_=None; rsn=None; kx=k
                for j in range(k+1, min(k+1+W, n)):
                    if tk=='break' and h[j]>pt:
                        exit_=h[j]; rsn='break'; kx=j; break
                    if tk=='n_ATR' and h[j]>=entry+na*a_ent:
                        exit_=entry+na*a_ent; rsn='n_ATR'; kx=j; break
                    if tk=='frac' and h[j]>=entry+ff*move:
                        exit_=entry+ff*move; rsn='frac'; kx=j; break
                    if l[j]<stop:
                        exit_=stop; rsn='stop'; kx=j; break
                if exit_ is None:
                    kx=min(k+1+W, n-1); exit_=c[kx]; rsn='horizon'
                gross=(exit_-entry)/entry*100.0  # long profit
                results.append((tk,na,ff,sa,fx,gross,rsn, point))
    return results

def main():
    take_vals=CVALS['TAKE']; n_atr_vals=CVALS['N_ATR']; frac_vals=CVALS['FFRAC']; s_atr_vals=CVALS['S_ATR']
    only=os.environ.get('PRES_PAIRS')
    plist=[x.strip() for x in only.split(',')] if only else PAIRS
    allres=[]
    for p in plist:
        t0=time.time(); bars=load_bars(p)
        if not bars: continue
        df=resample(bars); point=canon_point(p) or SPECS.get(p,{}).get('point') or 1e-4
        res=run_sweep(df, take_vals, n_atr_vals, frac_vals, s_atr_vals, point)
        allres+=res
        print(f'[{p}] imp={len(df)} res({take_vals})={len(res)} {time.time()-t0:.0f}s',flush=True)
    cols=['take','na','ffrac','satr','dfx','gross','rsn','point']
    out=pd.DataFrame(allres,columns=cols)
    out.to_csv(f'grid_out_{YEAR}.csv',index=False)
    # отчет
    for (tk,na,ff,sa),g in out.groupby(['take','na','ffrac','satr']):
        gd=g[(g.rsn!='stop')]
        print(f"take={tk:6s} na={na} ffrac={ff} satr={sa}: n={len(g)} gross_med={g.gross.median():+.4f}% "
              f"gross_mean={g.gross.mean():+.4f}% WR={100*(g.gross>0).mean():.0f}% "
              f"stop={100*(g.rsn=='stop').mean():.0f}% win_cell={100*((g.rsn!='stop')&(g.gross>0)).mean():.0f}%")

if __name__=='__main__':
    main()
