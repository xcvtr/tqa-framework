
import os,sys
os.environ.update(FB_TF="60min",FB_RAT="3",FB_L="3",FB_X="70",FB_ENTRY="limit")
sys.argv=["x"]; sys.path.insert(0,"/home/user/projects/tqa-f"); sys.path.insert(0,"/home/user/projects/tqa-f/research/h6-fibretr")
import fibretr_mtm_amp as F, numpy as np, pandas as pd
from strategies.trend_sma.data_provider import load_ticker_bars
p,y="usdcad",2024
bars=load_ticker_bars(p,f"{y}-01-01",f"{y}-12-31"); ev=F.make_events(p,F.resample(bars))
m1=load_ticker_bars(p,f"{y}-01-01",f"{y}-12-31")
d=pd.DataFrame({"ts":[b["ts"] for b in m1],"px":[b["prc"] for b in m1]}).sort_values("ts")
print("events",len(ev))
out=[]
for _,a,b,en,st,hh,ll,side in ev:
    sub=d[d.ts<pd.to_datetime(b,unit="s")]
    if sub.empty: continue
    ex=sub.px.iloc[-1]
    out.append(((en-ex) if side=="s" else (ex-en))/0.0001-2.0)
a=np.array(out)
print("n",len(a),"mean",round(a.mean(),2),"wr",round((a>0).mean()*100,1),"sum",round(a.sum(),1))
