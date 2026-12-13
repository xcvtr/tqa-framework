
import os,sys,pandas as pd,numpy as np
os.environ.update(FB_TF="60min",FB_ENTRY="both")
sys.path.insert(0,"/home/user/projects/tqa-f"); sys.path.insert(0,"/home/user/projects/tqa-f/research/h6-fibretr")
import fibretr_mtm_amp as FB
from strategies.trend_sma.data_provider import load_ticker_bars
bars=load_ticker_bars("eurusd","2022-01-03","2022-01-03")
h1=FB.resample(bars)
for b in h1[-3:]: print("H1",b["ts"],b["prc"])
print("M1 tail:")
for b in bars[-6:]: print(" ",b["ts"],b["prc"])
print("h1 ts tz:",h1[-1]["ts"], "bar ts type", type(bars[-1]["ts"]))
print("epoch h1 last",int(h1[-1]["ts"].timestamp()),"epoch m1 last",int(bars[-1]["ts"].timestamp()))
