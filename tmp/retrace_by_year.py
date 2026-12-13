#!/usr/bin/env python3
"""Post-impulse retracement depth per year: how often price actually reaches the 70% limit,
and how tight the stop distance is (in %), i.e. how many spread-widths the stop spans."""
import os, sys, warnings
warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
os.environ.update(dict(FB_TF='60min', FB_RAT='3', FB_L='3', FB_X='70', FB_ENTRY='limit'))
sys.path.insert(0, '/home/user/projects/tqa-f')
sys.path.insert(0, '/home/user/projects/tqa-f/research/h6-fibretr')
sys.path.insert(0, '/home/user/projects/tqa-f/strategies/fibretr')
import fibretr_mtm_amp as FB
from strategies.fibretr.detect import detect

TICKERS = 'eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audjpy,chfjpy,eurgbp,eurjpy,gbpchf,gbpjpy'.split(',')
rows = []
for y in [2022, 2023, 2024, 2025, 2026]:
    depth, stop_pct, reached, n = [], [], 0, 0
    for p in TICKERS:
        try:
            bars = FB.load_ticker_bars(p, f'{y}-01-01', f'{y}-12-31')
        except Exception:
            continue
        b = FB.resample(bars)
        if not b: continue
        hi = np.array([x['hi'] for x in b]); lo = np.array([x['lo'] for x in b])
        tss = np.array([int(x['ts'].timestamp()) for x in b], dtype='int64')
        for e in detect(b, {'X': 70, 'entry': 'limit', 'L': 3, 'rat': 3, 'atr_n': 14}):
            t = int(e['idx_impulse']); rng = e['hh'] - e['ll']
            if rng <= 0: continue
            end = int(e['sess_end_ts'].replace(tzinfo=__import__('datetime').timezone.utc).timestamp())
            j1 = int(np.searchsorted(tss, end, side='left'))
            if j1 <= t + 1: continue
            seg_hi = hi[t+1:j1]; seg_lo = lo[t+1:j1]
            if e['direction'] == 'LONG':
                retr = (e['hh'] - seg_lo.min()) / rng
                risk = e['level_limit'] - e['ll']
            else:
                retr = (seg_hi.max() - e['ll']) / rng
                risk = e['hh'] - e['level_limit']
            n += 1
            depth.append(min(retr, 2.0))
            stop_pct.append(risk / e['level_limit'] * 100)
            if retr >= 0.70: reached += 1
    d = np.array(depth); s = np.array(stop_pct)
    rows.append(dict(year=y, signals=n, pct_reaching_70=round(100*reached/max(n,1),1),
                     med_max_retr=round(float(np.median(d)),3) if n else None,
                     mean_stop_pct=round(float(s.mean()),3) if n else None,
                     med_stop_pct=round(float(np.median(s)),3) if n else None,
                     p25_stop=round(float(np.percentile(s,25)),3) if n else None))
    print(rows[-1], flush=True)
pd.DataFrame(rows).to_csv('/home/user/projects/tqa-f/tmp/retrace_by_year.csv', index=False)
