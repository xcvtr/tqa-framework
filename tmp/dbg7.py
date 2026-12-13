
import os,sys,pandas as pd,numpy as np
os.environ.update(FB_TF="60min",FB_ENTRY="both")
sys.path.insert(0,"/home/user/projects/tqa-f"); sys.path.insert(0,"/home/user/projects/tqa-f/research/h6-fibretr")
import fibretr_mtm_amp as FB
from strategies.trend_sma.data_provider import load_ticker_bars
p="eurusd"; A=[];B=[];N=[]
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
        if i1<i0: continue
        A.append(h1c[i]); B.append(px[i1]); N.append(i1-i0)
A=np.array(A);B=np.array(B)
print("n",len(A),"maxdiff",np.abs(A-B).max(),"meandiff",np.mean(A-B),"same",int((A==B).sum()),"min span",min(N))
