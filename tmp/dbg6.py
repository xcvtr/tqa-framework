
import os,sys,pandas as pd,numpy as np
sys.path.insert(0,"/home/user/projects/tqa-f")
from strategies.trend_sma.data_provider import load_ticker_bars
bars=load_ticker_bars("usdjpy","2022-01-10","2022-01-10")
print(len(bars),"first",bars[0]["ts"],"last",bars[-1]["ts"])
for b in bars[-15:]: print(b["ts"],b["prc"])
print("--- around 12:00-13:00 ---")
s=pd.Timestamp("2022-01-10 12:50"); e=pd.Timestamp("2022-01-10 13:02")
sel=[b for b in bars if s<=pd.Timestamp(b["ts"])<=e]
for b in sel: print(b["ts"],b["prc"])
