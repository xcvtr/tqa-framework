
import os,sys,pandas as pd,numpy as np
os.environ.update(FB_TF="60min",FB_ENTRY="both")
sys.path.insert(0,"/home/user/projects/tqa-f"); sys.path.insert(0,"/home/user/projects/tqa-f/research/h6-fibretr")
import fibretr_mtm_amp as FB
from strategies.trend_sma.data_provider import load_ticker_bars
from tqa_f.data.forex_specs import SPECS
for p in ["usdjpy","eurusd"]:
    A=[];B=[]
    for y in [2022,2023,2024,2025,2026]:
        bars=load_ticker_bars(p,f"{y}-01-01",f"{y}-12-31")
        if not bars: continue
        h1=FB.resample(bars); ts=np.array([int(b["ts"].timestamp()) for b in bars],dtype="int64"); px=np.array([b["prc"] for b in bars])
        h1ts=np.array([int(b["ts"].timestamp()) for b in h1]); h1c=np.array([b["prc"] for b in h1])
        pip=0.01 if p=="usdjpy" else 0.0001; sp=SPECS[p][3]
        for (_,te,tx,en,st0,hh,ll,side) in FB.make_events(p,h1):
            d=1 if side=="l" else -1
            i=int(np.searchsorted(h1ts,tx,"left"))-1; j=int(np.searchsorted(ts,tx,"right"))-1
            A.append((h1c[i]-en)*d/pip-sp); B.append((px[j]-en)*d/pip-sp)
    print(p,"n",len(A),"h1 mean",round(np.mean(A),2),"m1 mean",round(np.mean(B),2),"median diff",round(np.median(np.array(A)-np.array(B)),2))
