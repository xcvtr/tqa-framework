
import os,sys,pandas as pd,numpy as np
os.environ.update(FB_TF="60min",FB_ENTRY="both")
sys.path.insert(0,"/home/user/projects/tqa-f"); sys.path.insert(0,"/home/user/projects/tqa-f/research/h6-fibretr")
import fibretr_mtm_amp as FB
from strategies.trend_sma.data_provider import load_ticker_bars
p="eurusd"
rows=[]
for y in [2022,2023,2024,2025,2026]:
    bars=load_ticker_bars(p,f"{y}-01-01",f"{y}-12-31")
    if not bars: continue
    h1=FB.resample(bars); ts=np.array([int(b["ts"].timestamp()) for b in bars],dtype="int64"); px=np.array([b["prc"] for b in bars])
    h1ts=np.array([int(b["ts"].timestamp()) for b in h1]); h1c=np.array([b["prc"] for b in h1])
    for (_,te,tx,en,st0,hh,ll,side) in FB.make_events(p,h1):
        i=int(np.searchsorted(h1ts,tx,"left"))-1; j=int(np.searchsorted(ts,tx,"right"))-1
        rows.append((te,tx,h1c[i],px[j],ts[j],int(np.searchsorted(ts,tx,"right"))-int(np.searchsorted(ts,te,"right"))))
d=pd.DataFrame(rows,columns=["te","tx","h1c","m1p","tsj","nmin"]); d["dl"]=(d.h1c-d.m1p)*10000
print(d.dl.describe().round(1).to_string())
b=d.reindex(d.dl.abs().sort_values(ascending=False).index)[:10]
b["te"]=pd.to_datetime(b.te,unit="s"); b["tx"]=pd.to_datetime(b.tx,unit="s"); b["tsj"]=pd.to_datetime(b.tsj,unit="s")
print(b.round(2).to_string())
