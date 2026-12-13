#!/usr/bin/env python3
"""Сколько сделок фибо-детектор видит после момента X (проверка «live молчит = нет сигналов или баг»)."""
import sys, os, time, datetime
sys.path.insert(0, '/home/user/projects/tqa-f')
sys.path.insert(0, '/home/user/projects/tqa-f/research/h6-fibretr')
os.environ.setdefault('FB_ENTRY', 'limit')
import fibretr_mtm_amp as FB
from strategies.trend_sma.data_provider import load_ticker_bars as load_bars

SINCE = int(sys.argv[1]) if len(sys.argv) > 1 else int(time.time()) - 24 * 3600
PAIRS = 'eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audjpy,chfjpy,eurgbp,eurjpy,gbpchf,gbpjpy'.split(',')
start = (datetime.datetime.utcfromtimestamp(SINCE - 3*86400)).strftime('%Y-%m-%d')
n = 0
for p in PAIRS:
    bars = load_bars(p, start)
    b15 = FB.resample(bars)
    ev = FB.make_events(p, b15)
    hit = [e for e in ev if e[1] >= SINCE]
    n += len(hit)
    for e in hit:
        print(f"  {p:7s} entry={datetime.datetime.fromtimestamp(e[1], datetime.timezone(datetime.timedelta(hours=8))):%m-%d %H:%M} "
              f"exit={datetime.datetime.fromtimestamp(e[2], datetime.timezone(datetime.timedelta(hours=8))):%m-%d %H:%M} "
              f"px={e[3]:.5f} {'L' if e[7]=='l' else 'S'}")
print(f"\nвходов после {datetime.datetime.fromtimestamp(SINCE, datetime.timezone(datetime.timedelta(hours=8))):%F %H:%M}: {n}")
