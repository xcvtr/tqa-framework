#!/usr/bin/env python3
"""Event counts per year for the H1 fibretr config (detector only, no MTM)."""
import os, sys, pickle, json, datetime
import numpy as np, pandas as pd
os.environ.update(dict(PRES_YEAR='2026', FB_TF='60min', FB_RAT='3', FB_L='3', FB_X='70', FB_ENTRY='limit'))
sys.path.insert(0, '/home/user/projects/tqa-f')
sys.path.insert(0, '/home/user/projects/tqa-f/research/h6-fibretr')
sys.path.insert(0, '/home/user/projects/tqa-f/strategies/fibretr')
import fibretr_mtm_amp as FB

TICKERS = 'eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audjpy,chfjpy,eurgbp,eurjpy,gbpchf,gbpjpy'.split(',')
years = [2021, 2022, 2023, 2024, 2025, 2026]
rows = []
for y in years:
    ev = []
    active_pairs = 0
    nbars = 0
    for p in TICKERS:
        try:
            bars = FB.load_ticker_bars(p, f'{y}-01-01', f'{y}-12-31')
        except Exception:
            continue
        if not bars: continue
        active_pairs += 1
        b = FB.resample(bars)
        nbars += len(b)
        for e in FB.make_events(p, b):
            ev.append((e[0], int(e[1]), int(e[2], ) if False else int(e[1]), e[3], e[4], e[7]))
    months = set(datetime.datetime.utcfromtimestamp(t[1]).month for t in ev) if ev else set()
    first = min(t[1] for t in ev) if ev else None
    last = max(t[2] for t in ev) if ev else None
    rows.append(dict(year=y, pairs=active_pairs, bars=nbars, events=len(ev),
                     months=len(months),
                     first=datetime.datetime.utcfromtimestamp(first).isoformat() if first else None,
                     last=datetime.datetime.utcfromtimestamp(last).isoformat() if last else None))
    print(rows[-1], flush=True)
pd.DataFrame(rows).to_csv('/home/user/projects/tqa-f/tmp/events_by_year.csv', index=False)
