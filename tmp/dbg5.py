
import os,sys,pandas as pd,numpy as np
os.environ.update(FB_TF="60min",FB_ENTRY="both")
sys.path.insert(0,"/home/user/projects/tqa-f"); sys.path.insert(0,"/home/user/projects/tqa-f/research/h6-fibretr")
import fibretr_mtm_amp as FB
from strategies.trend_sma.data_provider import load_ticker_bars
bars=load_ticker_bars("usdjpy","2022-01-10","2022-01-10")
ts=np.array([int(b["ts"].timestamp()) for b in bars],dtype="int64"); px=np.array([b["prc"] for b in bars])
print("n",len(bars),"uniq ts",len(np.unique(ts)),"sorted",bool((np.diff(ts)>0).all()))
d=np.diff(ts); print("dt counts",pd.Series(d).value_counts().head(6).to_dict())
h1=FB.resample(bars)
for b in h1[:14]: print(b["ts"],b["prc"])
print("manual last<13:00:",px[np.searchsorted(ts,int(pd.Timestamp("2022-01-10 13:00").timestamp()),"left")-1])
