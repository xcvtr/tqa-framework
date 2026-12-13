
import os,sys
os.environ.update(FB_TF="1min",FB_ENTRY="both")
sys.path.insert(0,"/home/user/projects/tqa-f"); sys.path.insert(0,"/home/user/projects/tqa-f/research/h6-fibretr")
import fibretr_mtm_amp as FB
from strategies.trend_sma.data_provider import load_ticker_bars
for p in ["eurusd","xauusd"]:
    bars=load_ticker_bars(p,"2023-01-01","2023-12-31"); h1=FB.resample(bars)
    ev=FB.make_events(p,h1)
    print(p,"bars",len(bars),"events",len(ev),"per_day",round(len(ev)/260,1))
