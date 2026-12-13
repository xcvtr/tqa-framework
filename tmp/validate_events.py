import os, sys
sys.path.insert(0, '/home/user/projects/tqa-f')
import numpy as np
import fibretr_mtm_amp as FB

for pair in ("gbpchf", "eurusd", "audjpy"):
    bars = FB.load_ticker_bars(pair, "2026-11-01", "2026-12-04")
    b15 = FB.resample(bars)
    ev = FB.make_events(pair, b15)
    ts = np.array([int(b['ts'].timestamp()) for b in b15], dtype='int64')
    hi = np.array([b['hi'] for b in b15]); lo = np.array([b['lo'] for b in b15])
    bad_in = bad_ord = 0
    for (p, te, tx, epx, stop, hh, ll, side) in ev:
        i = int(np.searchsorted(ts, te))
        if not (lo[i] - 1e-9 <= epx <= hi[i] + 1e-9): bad_in += 1
        if te > tx: bad_ord += 1
    print(f"{pair}: events={len(ev)} entry_вне_бара={bad_in} entry>exit={bad_ord} "
          f"avg_ts_inside={sum(1 for e in ev if e[1] <= e[2])}")
