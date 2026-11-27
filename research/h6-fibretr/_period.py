import sys
sys.path.insert(0,'/home/user/projects/tqa-f'); sys.path.insert(0,'/home/user/projects/tqa-f/research/h6-fibretr')
from strategies.trend_sma.data_provider import load_ticker_bars
b=load_ticker_bars('eurusd','2023-01-01','2026-12-31')
print("n bars", len(b))
print("first", b[0]['ts'])
print("last", b[-1]['ts'])
print("days span", (b[-1]['ts']-b[0]['ts']).days)
