
import os,sys
os.environ.update(FB_TF="60min",FB_RAT="3",FB_L="3",FB_X="70",FB_ENTRY="limit")
sys.argv=["x"]; sys.path.insert(0,"/home/user/projects/tqa-f"); sys.path.insert(0,"/home/user/projects/tqa-f/research/h6-fibretr")
import fibretr_mtm_amp as F, numpy as np, pandas as pd
from strategies.trend_sma.data_provider import load_ticker_bars
p,y="usdcad",2024
bars=load_ticker_bars(p,f"{y}-01-01",f"{y}-12-31"); ev=F.make_events(p,F.resample(bars))
s=pd.to_datetime(min(e[1] for e in ev),unit="s").strftime("%Y-%m-%d")
e_=pd.to_datetime(max(e[2] for e in ev),unit="s").strftime("%Y-%m-%d")
m1=load_ticker_bars(p,s,e_)
ts=np.array([int(b["ts"].timestamp()) for b in m1],dtype="int64")
print("m1 n",len(m1),"sorted",bool((np.diff(ts)>0).all()),"dupes",int((np.diff(ts)==0).sum()),"s>e?",s,e_)
import datetime;print("tz",datetime.datetime.now().astimezone().tzinfo)
d=pd.DataFrame({"ts":[b["ts"] for b in m1],"px":[b["prc"] for b in m1]})
px=np.array([float(b["prc"]) for b in m1])
diff=[]
for k,(_,a,b,en,st,hh,ll,side) in enumerate(ev):
    i=int(np.searchsorted(ts,b,side="left"))-1
    p1=((en-px[i]) if side=="s" else (px[i]-en))/0.0001-2.0
    sub=d[d.ts<pd.to_datetime(b,unit="s")]
    ex=sub.px.iloc[-1]
    p2=((en-ex) if side=="s" else (ex-en))/0.0001-2.0
    if abs(p1-p2)>1e-9:
        diff.append((k,pd.to_datetime(b,unit="s"),ts[i],pd.to_datetime(ts[i],unit="s"),round(p1,1),round(p2,1)))
print("diffs",len(diff))
for x in diff[:6]: print(x)
