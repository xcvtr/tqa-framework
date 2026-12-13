#!/usr/bin/env python3
"""Per-year impulse statistics for H1 fibretr config: impulse size (rat), RR geometry (move/range), fills."""
import os, sys, datetime, warnings
warnings.filterwarnings('ignore')
import numpy as np, pandas as pd
os.environ.update(dict(PRES_YEAR='2026', FB_TF='60min', FB_RAT='3', FB_L='3', FB_X='70', FB_ENTRY='limit'))
sys.path.insert(0, '/home/user/projects/tqa-f')
sys.path.insert(0, '/home/user/projects/tqa-f/research/h6-fibretr')
sys.path.insert(0, '/home/user/projects/tqa-f/strategies/fibretr')
import fibretr_mtm_amp as FB
from strategies.fibretr.detect import detect

TICKERS = 'eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audjpy,chfjpy,eurgbp,eurjpy,gbpchf,gbpjpy'.split(',')
rows = []
for y in [2022, 2023, 2024, 2025, 2026]:
    rats, rrs, fills, n_ev, n_sig = [], [], 0, 0, 0
    for p in TICKERS:
        try:
            bars = FB.load_ticker_bars(p, f'{y}-01-01', f'{y}-12-31')
        except Exception:
            continue
        b = FB.resample(bars)
        cl = np.array([x['prc'] for x in b]); op = np.array([x['opn'] for x in b])
        hi = np.array([x['hi'] for x in b]); lo = np.array([x['lo'] for x in b])
        tss = np.array([int(x['ts'].timestamp()) for x in b], dtype='int64')
        evs = detect(b, {'X': 70, 'entry': 'limit', 'L': 3, 'rat': 3, 'atr_n': 14})
        n_sig += len(evs)
        for e in FB.make_events(p, b):
            n_ev += 1
            pair, ts_entry, ts_exit, en, st, hh, ll, side = e
            rats.append(abs(e[4]-e[3]) and 0)  # placeholder
        # impulse stats from raw detect events (not fills)
        for e in evs:
            t = int(e['idx_impulse']); L = int(e['L'])
            rng = e['hh'] - e['ll']
            mv = e['move']
            if rng > 0 and mv > 0:
                side = 1 if e['direction'] == 'LONG' else -1
                lvl = e['level_limit']; stop = e['ll'] if side == 1 else e['hh']
                risk = abs(lvl - stop); rew = abs((e['hh'] if side == 1 else e['ll']) - lvl)
                if risk > 0:
                    rrs.append(rew/risk)
            # impulse magnitude already filtered >=rat; record actual rat
    rows.append(dict(year=y, signals=n_sig, fills=n_ev,
                     fills_per_sig=round(n_ev/max(n_sig,1),3),
                     mean_RR=round(float(np.mean(rrs)),3) if rrs else None,
                     med_RR=round(float(np.median(rrs)),3) if rrs else None))
    print(rows[-1], flush=True)
pd.DataFrame(rows).to_csv('/home/user/projects/tqa-f/tmp/event_stats_by_year.csv', index=False)
