
import os,sys,pandas as pd,numpy as np
os.environ.update(FB_TF="60min",FB_ENTRY="both")
sys.path.insert(0,"/home/user/projects/tqa-f"); sys.path.insert(0,"/home/user/projects/tqa-f/research/h6-fibretr")
import fibretr_mtm_amp as FB
from strategies.trend_sma.data_provider import load_ticker_bars
from tqa_f.data.forex_specs import SPECS
p="eurusd"; pip=0.0001; sp=SPECS[p][3]
rows=[]
for y in [2022,2023,2024,2025,2026]:
    bars=load_ticker_bars(p,f"{y}-01-01",f"{y}-12-31")
    if not bars: continue
    h1=FB.resample(bars)
    ts=np.array([int(b["ts"].timestamp()) for b in bars],dtype="int64"); px=np.array([b["prc"] for b in bars])
    h1ts=np.array([int(b["ts"].timestamp()) for b in h1]); h1c=np.array([b["prc"] for b in h1])
    for (_,te,tx,en,st0,hh,ll,side) in FB.make_events(p,h1):
        d=1 if side=="l" else -1
        i=int(np.searchsorted(h1ts,tx,"left"))-1
        i0=int(np.searchsorted(ts,te+3600,"left")); i1=int(np.searchsorted(ts,tx,"left"))-1
        rows.append((te,tx,en,side,(h1c[i]-en)*d/pip-sp, None if i1<i0 else (px[i1]-en)*d/pip-sp))
d=pd.DataFrame(rows,columns=["te","tx","en","side","h1p","m1p"])
print("n",len(d),"m1 null",int(d.m1p.isna().sum()))
dd=d.dropna()
print("common n",len(dd),"h1 mean",round(dd.h1p.mean(),2),"m1 mean",round(dd.m1p.mean(),2),"diff max",round((dd.h1p-dd.m1p).abs().max(),3))
print("excluded h1 mean",round(d[d.m1p.isna()].h1p.mean(),2),"n",int(d.m1p.isna().sum()))
print(dd.head(8).to_string())
print('all h1 mean',round(d.h1p.mean(),2))
