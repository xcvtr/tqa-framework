
import os,sys,pandas as pd,numpy as np
os.environ.update(FB_TF="60min",FB_ENTRY="both")
sys.path.insert(0,"/home/user/projects/tqa-f"); sys.path.insert(0,"/home/user/projects/tqa-f/research/h6-fibretr")
import fibretr_mtm_amp as FB
from strategies.trend_sma.data_provider import load_ticker_bars
p="usdjpy"; y=2022
bars=load_ticker_bars(p,f"{y}-01-01",f"{y}-12-31"); h1=FB.resample(bars); ev=FB.make_events(p,h1)
ts=np.array([int(b["ts"].timestamp()) for b in bars],dtype="int64"); px=np.array([b["prc"] for b in bars])
h1ts=np.array([int(b["ts"].timestamp()) for b in h1]); h1c=np.array([b["prc"] for b in h1])
print("h1 bar keys",h1[0].keys())
e=ev[0]; te,tx,en=e[1],e[2],e[3]
print("te",pd.to_datetime(te,unit="s"),"tx",pd.to_datetime(tx,unit="s"),"en",en)
i=int(np.searchsorted(h1ts,tx,"left"))-1
print("h1 exit bar ts",pd.to_datetime(h1ts[i],unit="s"),"cl",h1c[i])
j=int(np.searchsorted(ts,tx,"right"))-1
print("m1 last bar ts",pd.to_datetime(ts[j],unit="s"),"prc",px[j])
print("m1 bars around tx:")
for k in range(j-3,j+2): print("  ",pd.to_datetime(ts[k],unit="s"),px[k])
print("last m1 bar of that day:",pd.to_datetime(ts[-1],unit="s"),px[-1])
