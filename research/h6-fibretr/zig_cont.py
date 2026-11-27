#!/usr/bin/env python3
"""CONTINUATION после коррекции для огромных топ-импульсов (зигзаг 15м, rat>=5, топ/сессия).
Для каждой глубины коррекции (0.5/0.618/0.786) по первому бару касания t_corr:
- повторный импульс от t_corr: max(h) или min(l) в окне W в сторону исходного импульса,
- крата в ATR(t_corr), доля от move, % пробоя исходной вершины, время до экстремума,
- негатив: откат ушёл за 1.0 до успеха; и контроль «от вершины сразу».
"""
import sys, os, pickle
import numpy as np
import pandas as pd

sys.path.insert(0, '/home/user/projects/tqa-f')
from strategies.trend_sma.data_provider import load_ticker_bars

PAIRS = ['eurusd','gbpusd','usdjpy','usdchf','usdcad','audusd','xauusd','eurjpy','eurgbp']
YEAR = 2025
ATR_N = 14
PIVOT = 3
MIN_RAT = 5.0
W = 96                     # окно продолжения, баров 15м
CACHE = 'ampl_boost/_m1cache'

def load_min(p):
    fp = os.path.join(CACHE, f'{p}_m1.pkl')
    return pickle.load(open(fp, 'rb'))

def resample_minutes(bars, rule='15min'):
    df = pd.DataFrame([{'ts': b['ts'], 'o': b['opn'], 'h': b['hi'], 'l': b['lo'], 'c': b['prc']}
                       for b in bars]).set_index('ts')
    return pd.DataFrame({
        'o': df['o'].resample(rule).first().dropna(),
        'h': df['h'].resample(rule).max().dropna(),
        'l': df['l'].resample(rule).min().dropna(),
        'c': df['c'].resample(rule).last().dropna()}).dropna()

def atr(df, n=ATR_N):
    tr = np.maximum(df['h']-df['l'],
          np.maximum((df['h']-df['c'].shift(1)).abs(), (df['l']-df['c'].shift(1)).abs()))
    return tr.ewm(alpha=1/n, adjust=False).mean()

def zigzag(df, mb):
    h,l,c,a = df['h'].values, df['l'].values, df['c'].values, atr(df).values
    n=len(c); look=mb
    ph=[i for i in range(look,n-look) if h[i]==h[i-look:i+look+1].max() and h[i]>h[i-1]]
    pl=[i for i in range(look,n-look) if l[i]==l[i-look:i+look+1].min() and l[i]<l[i-1]]
    piv=sorted(ph+pl)
    return piv,h,l,c,a

def main():
    dfa = {p: resample_minutes(load_min(p)) for p in PAIRS}
    tops=[]
    for p in PAIRS:
        df=dfa[p]; piv,h,l,c,a=zigzag(df,PIVOT); idx=df.index
        for i in range(len(piv)-1):
            i0,i1=piv[i],piv[i+1]
            rng=h[i0:i1+1].max()-l[i0:i1+1].min(); a0=a[i0]
            if not np.isfinite(a0) or a0<=0 or rng/a0<MIN_RAT: continue
            d=1 if c[i1]>c[i0] else -1
            tops.append((p,idx[i1],rng,a0,rng/a0,d,i1))
    imp=pd.DataFrame(tops,columns=['pair','t1','move','atr','rat','dir','i1'])
    imp['sess']=np.where(imp['t1'].dt.hour<8,0,np.where(imp['t1'].dt.hour<13,1,2))
    imp['date']=imp['t1'].dt.date
    top=imp.loc[imp.groupby(['pair','date','sess'])['rat'].idxmax()].reset_index(drop=True)
    print(f"топ-импульсов: {len(top)}",flush=True)

    # контроль и глубины
    def analyze_from(t_from_fn):
        rows=[]
        for _,r in top.iterrows():
            p,i1=r['pair'],r['i1']; df=dfa[p]
            h,l,c,a=df['h'].values,df['l'].values,df['c'].values,atr(df).values
            move=r['move']; d=int(r['dir']); ep=(h[i1] if d>0 else l[i1])
            t_start=i1
            ok,retr = t_from_fn()
            if retr is None: continue  # не достигло глубины
            end=min(t_start+1+W,len(c))
            if end<=t_start+1: continue
            if d>0:
                cont=(h[t_start+1:end].max()-min(c[t_start+1], c[t_start] if t_start>=0 else c[t_start])) if False else (h[t_start+1:end].max()-c[t_start])
                cont= h[t_start+1:end].max()-c[t_start]
                broke=bool((h[t_start+1:end]>ep).any())
                tt=int((t_start+1+np.argmax(h[t_start+1:end])) if len(h[t_start+1:end]) else t_start)
            else:
                cont=c[t_start]-l[t_start+1:end].min()
                broke=bool((l[t_start+1:end]<ep).any())
                tt=int(t_start+1+np.argmin(l[t_start+1:end]))
            a_c=a[t_start]
            rows.append((p,d,retr,r['rat'],cont,a_c,cont/a_c if a_c>0 else np.nan,cont/move,broke,tt-t_start))
        return pd.DataFrame(rows,columns=['pair','dir','retr','rat_imp','cont','atr_c','cont_atr','cont_frac','broke','t'])
    # контроль: от вершины сразу, с той же логикой W
    def ctrl():
        for _,r in top.iterrows():
            yield (0.0 if False else 0.0)  # marker
    # упрощённо: контроль = глубина 0 (сразу после вершины)
    def cont_ctrl(records):
        rows=[]
        for _,r in top.iterrows():
            p,i1=r['pair'],r['i1']; df=dfa[p]
            h,l,c,a=df['h'].values,df['l'].values,df['c'].values,atr(df).values
            move=r['move']; d=int(r['dir']); ep=(h[i1] if d>0 else l[i1]); t=i1
            end=min(t+1+W,len(c))
            if end<=t+1: continue
            a_c=a[t]
            if d>0:
                cont=h[t+1:end].max()-c[t]; broke=bool((h[t+1:end]>ep).any()); tt=int(t+1+np.argmax(h[t+1:end]))
            else:
                cont=c[t]-l[t+1:end].min(); broke=bool((l[t+1:end]<ep).any()); tt=int(t+1+np.argmin(l[t+1:end]))
            rows.append((p,d,0.0,r['rat'],cont,a_c,cont/a_c if a_c>0 else np.nan,cont/move,broke,tt-t))
        return pd.DataFrame(rows,columns=['pair','dir','retr','rat_imp','cont','atr_c','cont_atr','cont_frac','broke','t'])

    def run_depth(depth):
        # первый бар касания глубины, старт продолжения оттуда
        rows=[]
        for _,r in top.iterrows():
            p,i1=r['pair'],r['i1']; df=dfa[p]
            h,l,c,a=df['h'].values,df['l'].values,df['c'].values,atr(df).values
            move=r['move']; d=int(r['dir']); ep=(h[i1] if d>0 else l[i1])
            # найти первый бар k>i1 где откат достиг depth*move
            tc=None
            for k in range(i1+1,min(i1+1+W,len(c))):
                if d>0:
                    if ep-l[k] >= depth*move: tc=k; break
                else:
                    if h[k]-ep >= depth*move: tc=k; break
            if tc is None: continue
            end=min(tc+1+W,len(c))
            if end<=tc+1: continue
            a_c=a[tc]
            if d>0:
                cont=h[tc+1:end].max()-c[tc]; broke=bool((h[tc+1:end]>ep).any()); tt=int(tc+1+np.argmax(h[tc+1:end]))
            else:
                cont=c[tc]-l[tc+1:end].min(); broke=bool((l[tc+1:end]<ep).any()); tt=int(tc+1+np.argmin(l[tc+1:end]))
            rows.append((p,d,depth,r['rat'],cont,a_c,cont/a_c if a_c>0 else np.nan,cont/move,broke,tt-tc))
        return pd.DataFrame(rows,columns=['pair','dir','retr','rat_imp','cont','atr_c','cont_atr','cont_frac','broke','t'])

    ctrl=cont_ctrl(0)
    def show(name,df,neg=None):
        n=len(df)
        if n==0: print(f"{name}: нет данных"); return
        ca=df['cont_atr'].dropna(); cf=df['cont_frac'].dropna()
        print(f"\n{name}  n={n}")
        print(f"  cont/ATR: med={ca.median():.2f} p25={ca.quantile(.25):.2f} p75={ca.quantile(.75):.2f} p90={ca.quantile(.9):.2f} max={ca.max():.1f}")
        print(f"  cont/move: med={cf.median():.2f}  (повторный импульс = {cf.median()*100:.0f}% исходного)")
        print(f"  пробой исходной вершины: {100*df['broke'].mean():.1f}%")
        print(f"  время до макс: med={df['t'].median():.0f}бар({df['t'].median()*15/60:.1f}ч)")
        print(f"  по парам:")
        for pair,g in df.groupby('pair'):
            print(f"    {pair}: n={len(g)} WRbrk={100*g['broke'].mean():.0f}% cont_atr_med={g['cont_atr'].median():.2f}")
    show("КОНТРОЛЬ (продолжение сразу от вершины импульса)",ctrl)
    for dp in [0.5,0.618,0.786]:
        d=run_depth(dp)
        show(f"КОРРЕКЦИЯ до глубины {dp} -> continuation",d)

if __name__=='__main__':
    main()
