
import os,sys
os.environ.update(FB_TF="60min",FB_ENTRY="both")
sys.path.insert(0,"/home/user/projects/tqa-f"); sys.path.insert(0,"/home/user/projects/tqa-f/research/h6-fibretr")
import numpy as np, pandas as pd, fibretr_mtm_amp as FB
from strategies.trend_sma.data_provider import load_ticker_bars
p,y="usdjpy",2022
bars=load_ticker_bars(p,f"{y}-01-01",f"{y}-12-31"); h1=FB.resample(bars); ev=FB.make_events(p,h1)
ts=np.array([int(b["ts"].timestamp()) for b in bars],dtype="int64")
px=np.array([b["prc"] for b in bars],dtype="float64")
print("n m1",len(ts),"sorted",bool((np.diff(ts)>0).all()),"nulls",int(np.isnan(px).sum()))
t,h0=[b for b in h1 if True][0]["ts"], None
for (_,te,tx,en,st0,hh,ll,side) in ev[:3]:
    i0=int(np.searchsorted(ts,te,side="right")); i1=int(np.searchsorted(ts,tx,side="right"))-1
    print(pd.to_datetime(te,unit="s"),pd.to_datetime(tx,unit="s"),"i0",i0,"i1",i1,"en",en,"ex",px[i1],"t0",pd.to_datetime(ts[i0],unit="s"),"t1",pd.to_datetime(ts[i1],unit="s"))
