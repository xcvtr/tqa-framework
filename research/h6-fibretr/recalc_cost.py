import sys; sys.path.insert(0,'/home/user/projects/tqa-f')
import numpy as np, pandas as pd
from strategies.trend_sma.data_provider import load_ticker_bars
from strategies.fibretr.detect import detect
from tqa_f.data.forex_specs import SPECS, QUOTE_MAP

PIP={'usdjpy':0.01,'audjpy':0.01,'gbpjpy':0.01,'eurjpy':0.01,'xauusd':0.01}
def ps(p): return PIP.get(p,0.0001)
PAIRS=['audusd','audjpy','eurgbp','eurjpy','eurusd','gbpjpy','gbpusd','usdcad','usdchf','usdjpy','nzdusd','euraud','xauusd']
def pip_cost_usd(pair, prc):
    spec=SPECS[pair]; contract=spec[0]; pip=ps(pair)
    quote=QUOTE_MAP.get(pair,'USD')
    cvt=1.0
    if quote!='USD': cvt=prc if pair[3:]=='USD' else (1.0/prc if prc>0 else np.nan)
    return contract*pip*cvt

def tstat(v):
    v=np.array(v,float); v=v[np.isfinite(v)]
    if len(v)<2:return 0.0
    m,sd=np.mean(v),np.std(v,ddof=1)
    return m/(sd/np.sqrt(len(v))) if sd>0 else 0.0

# Спред AlfaForex (round-trip в пп) — в 2 раза больше на выход, спред в пп на круг
# Согласно AGENTS: "спред в пунктах (круг, половина на вход/выход)".
# Здесь применяем спред ПОЛНОСТЬЮ (round trip) как издержки на сделку.
rows=[]
for pair in PAIRS:
    b=load_ticker_bars(pair,'2019-01-01','2026-12-31')
    e=detect(b,{'X':70,'entry':'both','L':5,'rat':4.0,'atr_n':14})
    ts=np.array([int(x['ts'].timestamp()) for x in b],dtype='int64')
    hi=np.array([x['hi'] for x in b]);lo=np.array([x['lo'] for x in b]);cl=np.array([x['prc'] for x in b]);op=np.array([x['opn'] for x in b])
    p=ps(pair); spread_pp=SPECS[pair][3]  # спред в пп (round trip)
    for ev in e:
        t=int(ev['idx_impulse'])
        if t<0 or t>=len(cl)-1:continue
        ddir=1 if ev['direction']=='LONG' else -1
        hh,ll=float(ev['hh']),float(ev['ll'])
        if hh<=ll:continue
        end_ep=int(ev['sess_end_ts'].replace(tzinfo=__import__('datetime').timezone.utc).timestamp())
        end_idx=int(np.searchsorted(ts,end_ep,side='left'))-1
        if end_idx<=t:continue
        w=slice(t+1,end_idx+1);rmin=np.minimum.accumulate(lo[w]);rmax=np.maximum.accumulate(hi[w])
        f=0.7;rng=hh-ll;lvl=hh-f*rng if ddir==1 else ll+f*rng
        if ddir==1:
            lp=int(np.searchsorted(-rmin,-lvl,side='left'));lim=lp<len(rmin) and rmin[lp]<=lvl
            bp=int(np.searchsorted(rmax,hh,side='right'));bo=bp<len(rmax) and rmax[bp]>hh
        else:
            lp=int(np.searchsorted(rmax,lvl,side='left'));lim=lp<len(rmax) and rmax[lp]>=lvl
            bp=int(np.searchsorted(-rmin,-ll,side='right'));bo=bp<len(rmin) and rmin[bp]<ll
        if not(lim or bo):continue
        pos=lp if lim else bp; epx=lvl if lim else (hh if ddir==1 else ll)
        cost=pip_cost_usd(pair,(epx+cl[end_idx])/2)
        pnl=(cl[end_idx]-epx)*ddir/p - spread_pp  # round-trip спред
        year=int(ev['sess_end_ts'].year)
        rows.append((pair,year,pnl*cost))
df=pd.DataFrame(rows,columns=['pair','year','usd'])
print('=== БАЗА (без усилителей), честный спред AlfaForex round-trip ===')
print('n:',len(df),'итог USD:',round(df.usd.sum(),0))
print('mean USD/сделку:',round(df.usd.mean(),2))
print('WR:',round((df.usd>0).mean(),3))
byp=df.groupby('pair').usd.mean()
print('cross:',int((byp>0).sum()),'/13')
print('years:',df.groupby('year').usd.sum().round(0).to_dict())
# честный MDD M1-MTM (реализация на выходе, кумул)
# здесь реализация на баре конца сессии — посчитаем equity в порядке df
df2=df.copy(); df2['blk']=df2.year*100+ (df2.pair.astype('category').codes//1)
# MDD в USD по порядку строк (реализованная кривая, аппроксимация временного порядка)
df3=df.sort_values('earliest_ts') if 'earliest_ts' in df else df
# нет ts — посчитаем общий MDD по порядку (не по времени, аппроксимация)
ec=np.cumsum(df.usd.values)
mdd=float((np.maximum.accumulate(ec)-ec).max())
print('MDD USD (реализованная кривая, порядок строк):',round(mdd,0))
# ROI на капитал = полный ГО (как раньше)
go_full=723130.0
print('ROI на полный ГО ($723k):',round(df.usd.sum()/go_full*100,0),'%  | MDD% от ГО:',round(mdd/go_full*100,1))
