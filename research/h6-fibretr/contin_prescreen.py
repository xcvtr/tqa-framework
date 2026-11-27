#!/usr/bin/env python3
"""Сырой пре-скрин эджа двух стратегий от огромного топ-импульса (зигзаг 15м, rat>=5, топ1/сессия).

A. КОРРЕКЦИЯ (ПРОТИВ импульса): после up-импульса вход SHORT по close[i1] (играем откат вниз).
   Выход на первом баре, где обратное движение >= retr*move; стоп: цена противоположного (вверх)
   > входа + stop_f*ATR (импульс продолжился); горизонт W баров.
B. ПРОДОЛЖЕНИЕ (ПО импульсу): ждём коррекцию до corr*move, вход по close[первого бара касания],
   выход на пробое исходной вершины ep; стоп: уход глубже въхода - stop_f*ATR; горизонт W.

Метрика НА СДЕЛКУ в % цены (нормирована на спред как %цены). Без издержек (gross) и с спредом.
Аргументы: окно года (0=все пары последовательно). PYTHONHASHSEED=0 фикс.
"""
import sys, os, time, json
import numpy as np
import pandas as pd

sys.path.insert(0, '/home/user/projects/tqa-f')
from strategies.trend_sma.data_provider import load_ticker_bars

PAIRS = ['eurusd','gbpusd','usdjpy','usdchf','usdcad','audusd','nzdusd','audcad','audnzd','audjpy',
         'gbpnzd','audchf','euraud','chfjpy','eurgbp','eurchf','eurjpy','eurnzd','eurcad','eurnok',
         'gbpaud','gbpcad','gbpchf','gbpjpy','usdnok','usdzar','usdrub','eurrub','usdmxn','usddkk',
         'eurdkk','usdsek','eursek','cnyrub','tryrub','usdcny','eurcny','usdtry','eurtry','usdsgd','usdils']
YEAR = int(os.environ.get('PRES_YEAR', '2025'))
ATR_N = 14; PIVOT = 3; MIN_RAT = 5.0; W = 96
RETR_A = [0.2, 0.3, 0.382, 0.5, 0.618, 0.786]
CORR_B = [0.382, 0.5, 0.618, 0.786, 1.0]
STOP_F = 0.5   # стоп в ATR
SPECS = json.load(open('/home/user/projects/tqa-f/research/h6-fibretr/alfaspecs/ALFA_parsed.json'))
CACHE = 'ampl_boost/_m1cache'
os.makedirs('prescreen', exist_ok=True)

def ensure_cache(p):
    # переиспользуем существующий кеш если есть, иначе грузим из CH
    import pickle
    fp = f'{CACHE}/{p}_m1.pkl'
    if os.path.exists(fp):
        bars = pickle.load(open(fp,'rb'))
        return [b for b in bars if b['ts'].year == YEAR]
    bars = load_ticker_bars(p, f'{YEAR-1}-01-01', f'{YEAR+1}-01-01')
    return [b for b in bars if b['ts'].year == YEAR]

def resample(bars, rule='15min'):
    df = pd.DataFrame([{'ts': b['ts'], 'o': b['opn'], 'h': b['hi'], 'l': b['lo'], 'c': b['prc']} for b in bars]).set_index('ts')
    return pd.DataFrame({'o': df['o'].resample(rule).first().dropna(),
                         'h': df['h'].resample(rule).max().dropna(),
                         'l': df['l'].resample(rule).min().dropna(),
                         'c': df['c'].resample(rule).last().dropna()}).dropna()

def atr_series(df):
    tr = np.maximum(df['h']-df['l'], np.maximum((df['h']-df['c'].shift(1)).abs(), (df['l']-df['c'].shift(1)).abs()))
    return tr.ewm(alpha=1/ATR_N, adjust=False).mean().values

def zigzag(df):
    h,l,c,a = df['h'].values, df['l'].values, df['c'].values, atr_series(df)
    n=len(c); look=PIVOT
    ph=[i for i in range(look,n-look) if h[i]==h[i-look:i+look+1].max() and h[i]>h[i-1]]
    pl=[i for i in range(look,n-look) if l[i]==l[i-look:i+look+1].min() and l[i]<l[i-1]]
    piv=sorted(ph+pl); return piv,h,l,c,a

def toplot(df):
    piv,h,l,c,a = zigzag(df); idx=df.index
    tops=[]
    for i in range(len(piv)-1):
        i0,i1=piv[i],piv[i+1]
        rng=h[i0:i1+1].max()-l[i0:i1+1].min(); a0=a[i0]
        if not np.isfinite(a0) or a0<=0 or rng/a0<MIN_RAT: continue
        d=1 if c[i1]>c[i0] else -1
        tops.append((idx[i1],rng,a0,rng/a0,d,i1))
    imp=pd.DataFrame(tops,columns=['t1','move','atr','rat','dir','i1'])
    imp['sess']=np.where(imp['t1'].dt.hour<8,0,np.where(imp['t1'].dt.hour<13,1,2))
    imp['date']=imp['t1'].dt.date
    return imp.loc[imp.groupby(['date','sess'])['rat'].idxmax()].reset_index(drop=True)

def sim_top(df, name, ddir, i1, mv, ep, entry_i):
    """Общая прогулка после импульса. ddir>0: импульс вверх.
    Возвращает (n, per-script) — фактически логику выносим отдельно."""
    pass

def run_A_up(df, i1, mv, ep, entry):
    """up-импульс: A = SHORT, играем коррекцию вниз."""
    h,l,c,a = df['h'].values, df['l'].values, df['c'].values, atr_series(df)
    rows=[]
    for rg in RETR_A:
        out=None; k=None
        for j in range(i1+1, min(i1+1+W, len(c))):
            # коррекция вниз от входа (short профицит)
            dn = entry - l[j]
            if dn >= rg*mv:
                k=j; out=c[j]; rsn='depth'; break
            if h[j] > entry + STOP_F*a[i1]:
                # стоп: цена пошла ВВЕРХ, импульс продолжается
                k=j; out=entry + STOP_F*a[i1]; rsn='stop'; break
        if out is None:
            k = min(i1+W, len(c)-1); out=c[k]; rsn='horizon'
        rows.append((rg, out, entry, rsn, k-(i1+1)))
    return rows

def run_A_down(df, i1, mv, ep, entry):
    """down-импульс: A = LONG, играем коррекцию вверх."""
    h,l,c,a = df['h'].values, df['l'].values, df['c'].values, atr_series(df)
    rows=[]
    for rg in RETR_A:
        out=None; k=None
        for j in range(i1+1, min(i1+1+W, len(c))):
            up = h[j] - entry
            if up >= rg*mv:
                k=j; out=c[j]; rsn='depth'; break
            if l[j] < entry - STOP_F*a[i1]:
                k=j; out=entry - STOP_F*a[i1]; rsn='stop'; break
        if out is None:
            k = min(i1+W, len(c)-1); out=c[k]; rsn='horizon'
        rows.append((rg, out, entry, rsn, k-(i1+1)))
    return rows

def run_B_up(df, i1, mv, ep, entry_at_ep):
    """up-импульс: B = LONG после коррекции вниз до corr, тейк — пробой ep."""
    h,l,c,a = df['h'].values, df['l'].values, df['c'].values, atr_series(df)
    out_all={}
    for cr in CORR_B:
        tc=None
        for j in range(i1+1, min(i1+1+W, len(c))):
            if ep - l[j] >= cr*mv: tc=j; break
        if tc is None: out_all[cr]=None; continue
        entry=c[tc]
        res=None
        for j in range(tc+1, min(tc+1+W, len(c))):
            if h[j] > ep:
                res=(cr, ep, entry, 'breakout', j-(tc+1)); break
            if l[j] < entry - STOP_F*a[tc]:
                res=(cr, entry - STOP_F*a[tc], entry, 'stop', j-(tc+1)); break
        if res is None:
            j=min(tc+1+W, len(c)-1); res=(cr, c[j], entry, 'horizon', j-(tc+1))
        out_all[cr]=res
    return out_all

def run_B_down(df, i1, mv, ep, entry_at_ep):
    h,l,c,a = df['h'].values, df['l'].values, df['c'].values, atr_series(df)
    out_all={}
    for cr in CORR_B:
        tc=None
        for j in range(i1+1, min(i1+1+W, len(c))):
            if h[j] - ep >= cr*mv: tc=j; break
        if tc is None: out_all[cr]=None; continue
        entry=c[tc]
        res=None
        for j in range(tc+1, min(tc+1+W, len(c))):
            if l[j] < ep:
                res=(cr, ep, entry, 'breakout', j-(tc+1)); break
            if h[j] > entry + STOP_F*a[tc]:
                res=(cr, entry + STOP_F*a[tc], entry, 'stop', j-(tc+1)); break
        if res is None:
            j=min(tc+1+W, len(c)-1); res=(cr, c[j], entry, 'horizon', j-(tc+1))
        out_all[cr]=res
    return out_all

from tqa_f.data.forex_specs import SPECS as SPECS_CANON
def canon_point(p):
    s=SPECS_CANON.get(p)
    return s[1] if s else None

def main():
    A_cols=[]; B_cols=[]
    dfa={}
    only=os.environ.get('PRES_PAIRS')
    plist=[x.strip() for x in only.split(',')] if only else PAIRS
    for p in plist:
        t0=time.time()
        bars=ensure_cache(p)
        if not bars:
            print(f'[{p}] nodata',flush=True); continue
        df=resample(bars); dfa[p]=df
        point=canon_point(p) or SPECS.get(p,{}).get('point')
        sp_pts=SPECS.get(p,{}).get('spread_pts')
        sp_pct=SPECS.get(p,{}).get('spread_pct')
        median_px=float(df['c'].median())
        # спред в %цены (round-trip)
        if sp_pct: spr_pct=float(sp_pct)
        elif sp_pts and point: spr_pct=float(sp_pts*point)/median_px*100.0
        else: spr_pct=0.0
        if point is None:
            # оценка по тику
            d=np.abs(np.diff(df['c'].values)); d=d[d>0]
            point=float(np.min(d)) if len(d) else 0
            if sp_pts: spr_pct=float(sp_pts*point)/median_px*100.0
        top=toplot(df)
        for _,r in top.iterrows():
            i1=int(r['i1']); mv=float(r['move']); d=int(r['dir']); ep=float(df['h'].iloc[i1] if d>0 else df['l'].iloc[i1])
            entry=float(df['c'].iloc[i1])
            if d>0:
                for rg,out,en,rsn,dt in run_A_up(df,i1,mv,ep,entry):
                    gross=(out-en)/en*100.0*(-1)   # вниз = профит
                    A_cols.append((p,rg,gross,gross-spr_pct,rsn))
                for cr,res in run_B_up(df,i1,mv,ep,entry).items():
                    if res is None: continue
                    crd,out,en,rsn,dt=res
                    gross=(out-en)/en*100.0
                    B_cols.append((p,crd,gross,gross-spr_pct,rsn))
            else:
                for rg,out,en,rsn,dt in run_A_down(df,i1,mv,ep,entry):
                    gross=(out-en)/en*100.0
                    A_cols.append((p,rg,gross,gross-spr_pct,rsn))
                for cr,res in run_B_down(df,i1,mv,ep,entry).items():
                    if res is None: continue
                    crd,out,en,rsn,dt=res
                    gross=(out-en)/en*100.0
                    B_cols.append((p,crd,gross,gross-spr_pct,rsn))
        print(f'[{p}] top={len(top)} A={sum(1 for x in A_cols if x[0]==p)} {time.time()-t0:.0f}s',flush=True)
    A=pd.DataFrame(A_cols,columns=['pair','param','gross','net','rsn'])
    B=pd.DataFrame(B_cols,columns=['pair','param','gross','net','rsn'])
    A.to_csv('prescreen/A_{}.csv'.format(YEAR),index=False)
    B.to_csv('prescreen/B_{}.csv'.format(YEAR),index=False)
    print('\n========== STRATEGY A (КОРРЕКЦИЯ против импульса) ==========')
    for rg,g in A.groupby('param'):
        print(f"depth={rg}: n={len(g)} gross mean={g['gross'].mean():+.3f}% med={g['gross'].median():+.3f}% "
              f"net(после спреда) mean={g['net'].mean():+.3f}% med={g['net'].median():+.3f}% "
              f"WRgross={100*(g['gross']>0).mean():.0f}% WRnet={100*(g['net']>0).mean():.0f}% "
              f"stop={100*(g['rsn']=='stop').mean():.0f}% depth={100*(g['rsn']=='depth').mean():.0f}% hor={100*(g['rsn']=='horizon').mean():.0f}%")
    print('\n========== STRATEGY B (ПРОДОЛЖЕНИЕ по импульсу после коррекции) ==========')
    for cr,g in B.groupby('param'):
        print(f"corr={cr}: n={len(g)} gross mean={g['gross'].mean():+.3f}% med={g['gross'].median():+.3f}% "
              f"net mean={g['net'].mean():+.3f}% med={g['net'].median():+.3f}% "
              f"WRgross={100*(g['gross']>0).mean():.0f}% WRnet={100*(g['net']>0).mean():.0f}% "
              f"break={100*(g['rsn']=='breakout').mean():.0f}% stop={100*(g['rsn']=='stop').mean():.0f}% hor={100*(g['rsn']=='horizon').mean():.0f}%")

if __name__=='__main__':
    main()
