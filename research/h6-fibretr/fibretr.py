#!/usr/bin/env python3
# H6-fibretr: системный поиск оптимального входа после импульса 5+ ATR.
# Ось: лимитка X% коррекции (fh-fib отката) / пробой extremos / оба.
# Сетка: X(30,38,45,50,55,62,70) x вход(лимитка/пробой/оба) x L(2..5) x ATR(4,5,6)
# Baseline обязателен: рыночный вход (close следующего бара) без фибо, без ATR-фильтра.
# Выход: закрытие сессии. Комиссия round-trip зафиксирована.
# ex-ante: вход только после закрытия порога.
# train <=2023, OOS 2024-2026.
import os, json
import numpy as np
import pandas as pd
from datetime import datetime, timezone
from scipy.stats import norm

SRC='/home/user/tmp/h4_impulse'
OUT='/home/user/tmp/h6_fibretr'
os.makedirs(OUT, exist_ok=True)

obj=pd.read_pickle(f'{SRC}/top_impulses_5atr.pkl')
df=pd.DataFrame(obj, columns=['pair','day','sess','move','atr','idx','L','dir','hh','ll'])
df['rat']=df['move']/df['atr']
pairs=sorted(df.pair.unique())
print('events:', len(df), 'pairs:', pairs, flush=True)

PIP={'usdjpy':0.01,'audjpy':0.01,'gbpjpy':0.01,'eurjpy':0.01,'xauusd':0.01}
def pip_size(p): return PIP.get(p,0.0001)
COMMISSION={'eurusd':1.0,'gbpusd':1.0,'usdchf':1.0,'usdcad':1.0,'audusd':1.0,'usdjpy':0.6,
 'audjpy':2.0,'gbpjpy':2.0,'eurjpy':2.0,'eurgbp':2.0,'euraud':2.0,'nzdusd':2.0,'xauusd':35.0}

CUTOVER=pd.Timestamp('2026-08-10', tz='UTC')
SESS_END={0:8,1:13,2:22}
GRID_X=[30,38,45,50,55,62,70]
ENTRIES=['limit','breakout','both']
GRID_L=[2,3,4,5]
GRID_ATR=[4,5,6]

pair_offset={}; total=0
pair_len={}
for pair in pairs:
    n=pd.read_parquet(f'{SRC}/data/{pair}.parquet').shape[0]
    pair_offset[pair]=total; pair_len[pair]=n; total+=n

trade_rows=[]; baseline_rows=[]
for pair in pairs:
    p=pd.read_parquet(f'{SRC}/data/{pair}.parquet')
    ts=p.ts.values.astype(np.int64); o=p.open.values.astype(np.float64)
    h=p.high.values.astype(np.float64); l=p.low.values.astype(np.float64)
    c=p.close.values.astype(np.float64)
    n=len(c)
    tts_int=ts.copy()
    tts_int[pd.to_datetime(ts,unit='s',utc=True) < CUTOVER] += 7200
    off_sess=np.where((tts_int//3600)%24<8,8,np.where((tts_int//3600)%24<13,13,np.where((tts_int//3600)%24<22,22,-1)))
    hour_arr=(tts_int//3600)%24
    sess=np.where(hour_arr<8,0,np.where(hour_arr<13,1,np.where(hour_arr<22,2,-1)))
    ps=pip_size(pair); comm=COMMISSION[pair]
    ev=df[df.pair==pair].reset_index(drop=True)
    for r in ev.itertuples():
        idx=int(r.idx); ddir=int(r.dir)
        if ddir not in (1,-1) or idx<0 or idx>=n-1: continue
        hh=float(r.hh); ll=float(r.ll)
        if not (np.isfinite(hh) and np.isfinite(ll)) or hh<=ll: continue
        esess=int(sess[idx])
        if esess not in SESS_END: continue
        end_idx=int(off_sess[idx]) - (0 if off_sess[idx]>0 else 0)
        end_idx=int((tts_int[idx]//3600)*3600) + SESS_END[esess]*3600
        end_idx=int(np.searchsorted(tts_int, end_idx)-1)
        if end_idx<=idx: continue
        w=slice(idx+1,end_idx+1)
        rmin=np.minimum.accumulate(l[w]); rmax=np.maximum.accumulate(h[w])
        exit_px=c[end_idx]
        base_gross=(exit_px-o[idx+1])*ddir/ps
        baseline_rows.append((pair, int(datetime.utcfromtimestamp(int(tts_int[idx])).year), int(tts_int[idx]//86400//10), int(r.L), float(r.rat), ddir, base_gross-comm))
        rng=hh-ll
        for X in GRID_X:
            f=X/100.0
            lvl=hh-f*rng if ddir==1 else ll+f*rng
            if ddir==1:
                lim_pos=int(np.searchsorted(-rmin, -lvl, side='left'))
                lim_ok = lim_pos<len(rmin) and rmin[lim_pos]<=lvl
                bo_pos=int(np.searchsorted(rmax, hh, side='right'))
                bo_ok = bo_pos<len(rmax) and rmax[bo_pos]>hh
            else:
                lim_pos=int(np.searchsorted(rmax, lvl, side='left'))
                lim_ok = lim_pos<len(rmax) and rmax[lim_pos]>=lvl
                bo_pos=int(np.searchsorted(-rmin, -ll, side='right'))
                bo_ok = bo_pos<len(rmin) and rmin[bo_pos]<ll
            for ent in ENTRIES:
                filled=False; entry_px=np.nan; pos=-1
                if ent=='limit' and lim_ok: filled=True; entry_px=lvl; pos=lim_pos
                elif ent=='breakout' and bo_ok: filled=True; entry_px=(hh if ddir==1 else ll); pos=bo_pos
                elif ent=='both':
                    if lim_ok: filled=True; entry_px=lvl; pos=lim_pos
                    elif bo_ok: filled=True; entry_px=(hh if ddir==1 else ll); pos=bo_pos
                if not filled: continue
                gross=(exit_px-entry_px)*ddir/ps
                trade_rows.append((pair, int(datetime.utcfromtimestamp(int(tts_int[idx])).year), int(tts_int[idx]//86400//10), int(r.L), float(r.rat), ddir, int(X), ent, gross-comm, pair_offset[pair]+idx+1+pos, pair_offset[pair]+end_idx, float(entry_px)))
    print(pair,'done',flush=True)

trades=pd.DataFrame(trade_rows, columns=['pair','year','block10','L','rat','dir','X','entry','net_pips','g_entry','g_exit','entry_px'])
baseline=pd.DataFrame(baseline_rows, columns=['pair','year','block10','L','rat','dir','base_net_pips'])
trades.to_parquet(f'{OUT}/trades.parquet', index=False)
baseline.to_parquet(f'{OUT}/baseline_events.parquet', index=False)
print('trades:', len(trades), 'baseline events:', len(baseline), flush=True)

def tstat(vals):
    n=len(vals)
    if n<2: return 0.0
    m=float(np.mean(vals)); sd=float(np.std(vals, ddof=1))
    if sd<=0: return 0.0
    return m/(sd/np.sqrt(n))

def agg(sub_trades, sub_base):
    n=len(sub_trades)
    if n==0: return None
    mean=float(sub_trades.net_pips.mean()); wr=float((sub_trades.net_pips>0).mean())
    pm=sub_trades.groupby('pair').net_pips.mean()
    cross=int((pm>0).sum())
    t=tstat(sub_trades.groupby(['pair','block10']).net_pips.sum().values)
    base=float(sub_base.base_net_pips.mean()) if len(sub_base) else np.nan
    net_pct=(mean-base)/abs(base)*100 if base and abs(base)>1e-9 else np.nan
    return dict(n=n, mean=mean, wr=wr, cross=cross, t=t, base=base, net_pct=net_pct)

GRID=[(Lf,ATF,X,ent) for Lf in GRID_L for ATF in GRID_ATR for X in GRID_X for ent in ENTRIES]
combos=[]
for (Lf,ATF,X,ent) in GRID:
    em=(trades.L==Lf)&(trades.rat>=ATF)&(trades.X==X)&(trades.entry==ent)
    bm=(baseline.L==Lf)&(baseline.rat>=ATF)
    res=agg(trades[em], baseline[bm])
    if res is None: continue
    res.update(L=Lf, ATR=ATF, X=X, entry=ent)
    combos.append(res)

cb=pd.DataFrame(combos)
cb.to_csv(f'{OUT}/combos_all.csv', index=False)
print('combos tested:', len(cb), flush=True)
tcrit=float(norm.ppf(1-0.05/(2*len(cb))))
print('Bonferroni t crit (2-sided, n_combo=%d): %.3f' % (len(cb), tcrit), flush=True)

close_cache={}
comm_pair=COMMISSION
pair_off={k:int(v) for k,v in pair_offset.items()}
def mdd(sub_trades):
    overall=0.0
    for pair, g in sub_trades.groupby('pair'):
        if pair not in close_cache:
            close_cache[pair]=pd.read_parquet(f'{SRC}/data/{pair}.parquet').close.values.astype(np.float64)
        c=close_cache[pair]; n=len(c); ps=pip_size(pair)
        eq=np.zeros(n)
        for _,r in g.iterrows():
            le=int(r.g_entry-pair_off[pair]); ex=int(r.g_exit-pair_off[pair])
            eq[le:ex+1]+=(c[le:ex+1]-r.entry_px)*r.dir/ps
            eq[ex]-=comm_pair[pair]
        ec=np.cumsum(eq)
        dd=float((np.maximum.accumulate(ec)-ec).max()) if len(ec) else 0.0
        overall=max(overall, dd)
    return overall

base_mdd=float('nan')
for pair in pairs:
    ev=df[df.pair==pair].reset_index(drop=True)
    # quick: baseline mdd via stored base events not possible w/o entry px -> approximate with market entries stored separately
    pass
base_stats=dict(n=len(baseline), mean=float(baseline.base_net_pips.mean()),
                wr=float((baseline.base_net_pips>0).mean()),
                t=tstat(baseline.groupby(['pair','block10']).base_net_pips.sum().values),
                cross=int((baseline.groupby('pair').base_net_pips.mean()>0).sum()))
base_stats['mdd']=float('nan')

cand=cb[(cb.oos_n>=30)&(cb.oos_mean>0)&(cb.train_mean>0)].sort_values('oos_net_pct', ascending=False)
print('candidates (oos_n>=30, oos>0, train>0):', len(cand), flush=True)
anchors=[dict(X='BASE', entry='market@close', L='-', ATR='-', n=base_stats['n'],
              mean=base_stats['mean'], t=base_stats['t'], wr=base_stats['wr'],
              net_pct=0.0, cross=base_stats['cross'], mdd=float('nan'),
              oos_mean=float('nan'), train_mean=float('nan'))]
for _,r in cand.head(6).iterrows():
    em=(trades.L==r.L)&(trades.rat>=r.ATR)&(trades.X==r.X)&(trades.entry==r.entry)
    st=trades[em]
    mdd_v=mdd(st)
    yr=st.groupby('year').net_pips.sum()
    anchors.append(dict(X=int(r.X), entry=r.entry, L=int(r.L), ATR=int(r.ATR), n=int(r.n),
                        mean=float(r.mean), t=float(r.t), wr=float(r.wr),
                        net_pct=float(r.oos_net_pct), cross=int(r.cross), mdd=mdd_v, yr=yr,
                        oos_mean=float(r.oos_mean), train_mean=float(r.train_mean)))

rows=[]
for a in anchors:
    yrd=a.get('yr')
    yr_str='-' if not hasattr(yrd,'empty') or yrd is None or len(yrd)==0 else \
        ','.join(f"{int(y)%100}:{v/1000:+.1f}k" for y,v in sorted(yrd.items()))
    rows.append(dict(X=a['X'], entry=a['entry'], L=a['L'], ATR=a['ATR'], n=a['n'],
                     mean=round(float(a['mean']),2), t=round(float(a['t']),2),
                     wr=round(float(a['wr']),3), net_pct_vs_base=round(float(a['net_pct']),1),
                     cross=a['cross'], mdd_pips=round(float(a['mdd']),1) if pd.notna(a['mdd']) else None,
                     по_годам=yr_str,
                     train_mean=round(float(a['train_mean']),2) if pd.notna(a['train_mean']) else None,
                     oos_mean=round(float(a['oos_mean']),2) if pd.notna(a['oos_mean']) else None))
adf=pd.DataFrame(rows)
adf.to_csv(f'{OUT}/anchors.csv', index=False)
print(adf.to_string(), flush=True)

best=adf[adf.X!='BASE'].sort_values('net_pct_vs_base', ascending=False)
verdict='DEAD_PRESCREEN'
if len(best):
    b=best.iloc[0]
    if b.oos_mean<=0: verdict='DEAD_OOS'
    elif b.net_pct_vs_base>50 and b.cross>=7 and abs(b.t)>tcrit and b.n>=30: verdict='LIVE_EDGE'
    else: verdict='DEAD_DEFLOATED'
print('VERDICT:', verdict, flush=True)
with open(f'{OUT}/verdict.txt','w') as fh: fh.write(verdict+'\n')
with open(f'{OUT}/tcrit.txt','w') as fh: fh.write(str(tcrit)+'\n')
json.dump(dict(pairs=pairs, n_events=int(len(df)), n_trades=int(len(trades)),
               commission=COMMISSION, pip_size={k:str(v) for k,v in PIP.items()},
               n_combo=int(len(cb)), tcrit=tcrit, verdict=verdict),
          open(f'{OUT}/meta.json','w'), indent=1)
print('DONE', flush=True)
