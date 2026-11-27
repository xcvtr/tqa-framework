#!/usr/bin/env python3
"""Диагностика trail-бага H6-fibretr на eurusd. Пишет /tmp/trail_debug.txt"""
import sys, numpy as np
from datetime import timezone as tz
from datetime import datetime
sys.path.insert(0, '/home/user/projects/tqa-f')
from strategies.trend_sma.data_provider import load_ticker_bars
from strategies.fibretr.detect import detect, atr_series

tk = 'eurusd'
bars = load_ticker_bars(tk, '2019-01-01', '2026-12-31')
events = detect(bars, {'X': 70, 'entry': 'both', 'L': 5, 'rat': 4.0, 'atr_n': 14})
ts = np.array([int(b['ts'].timestamp()) for b in bars], dtype='int64')
hi = np.array([b['hi'] for b in bars]); lo = np.array([b['lo'] for b in bars]); cl = np.array([b['prc'] for b in bars])
atr = atr_series(bars, 14)
p = 0.0001; cost = 100000 * p; spread = 1.4; f = 0.7
UTC = tz.utc

lines = [f"bars={len(bars)} events={len(events)}"]
outs = []
for e in events:
    t = int(e['idx_impulse'])
    if t < 0 or t >= len(cl) - 1: continue
    ddir = 1 if e['direction'] == 'LONG' else -1
    hh, ll = float(e['hh']), float(e['ll'])
    if not (np.isfinite(hh) and np.isfinite(ll)) or hh <= ll: continue
    end_ep = int(e['sess_end_ts'].replace(tzinfo=tz.utc).timestamp())
    end_idx = int(np.searchsorted(ts, end_ep, side='left')) - 1
    if end_idx <= t: continue
    rng = hh - ll; lvl = hh - f * rng if ddir == 1 else ll + f * rng
    w = slice(t + 1, end_idx + 1)
    rmin = np.minimum.accumulate(lo[w]); rmax = np.maximum.accumulate(hi[w])
    if ddir == 1:
        lim = int(np.searchsorted(-rmin, -lvl, side='left')); lim_ok = lim < len(rmin) and rmin[lim] <= lvl
        bo = int(np.searchsorted(rmax, hh, side='right')); bo_ok = bo < len(rmax) and rmax[bo] > hh
    else:
        lim = int(np.searchsorted(rmax, lvl, side='left')); lim_ok = lim < len(rmax) and rmax[lim] >= lvl
        bo = int(np.searchsorted(-rmin, -ll, side='right')); bo_ok = bo < len(rmin) and rmin[bo] < ll
    if not (lim_ok or bo_ok): continue
    pos = lim if lim_ok else bo; epx = lvl if lim_ok else (hh if ddir == 1 else ll)
    atr0 = float(atr[t])
    if pos + 1 > end_idx: continue
    seg_i = t + 1 + pos + 1; seg_hi = hi[seg_i:end_idx + 1]; seg_lo = lo[seg_i:end_idx + 1]
    px_out = float(cl[end_idx])
    exit_i = end_idx
    if ddir == 1:
        rmx = np.maximum.accumulate(seg_hi); act = rmx - epx >= 1.0 * atr0
        if act.any():
            hit = act & (seg_lo <= rmx - 2.0 * atr0)
            if hit.any():
                i = int(np.argmax(hit)); px_out = rmx[i] - 2.0 * atr0; exit_i = seg_i + i
    else:
        rmn = np.minimum.accumulate(seg_lo); act = epx - rmn >= 1.0 * atr0
        if act.any():
            hit = act & (seg_hi >= rmn + 2.0 * atr0)
            if hit.any():
                i = int(np.argmax(hit)); px_out = rmn[i] + 2.0 * atr0; exit_i = seg_i + i
    bu = ((px_out - epx) * ddir / p - spread) * cost
    outs.append((t, int(ts[end_idx]), exit_i, epx, px_out, bu, e['direction'], int(e['sess'])))

# топ по PnL
outs.sort(key=lambda x: -x[5])
lines.append("== TOP-15 trail PnL (SORTED) ==")
for x in outs[:15]:
    t_imp = datetime.fromtimestamp(int(ts[x[0]]), UTC).strftime('%Y-%m-%d %H:%M')
    t_end = datetime.fromtimestamp(int(x[1]), UTC).strftime('%m-%d %H:%M')
    t_exit = datetime.fromtimestamp(int(ts[x[2]]), UTC).strftime('%m-%d %H:%M')
    lines.append(f"sess={x[7]} {x[6]} imp={t_imp} end={t_end} exit={t_exit} entry={x[3]:.5f} pxout={x[4]:.5f} bu={x[5]:.0f}")

# проверка: хвост PnL > 5000 (физически нереально за сессию)
big = [x for x in outs if abs(x[5]) > 3000]
lines.append(f"n= {len(outs)}  |bu|>3000: {len(big)}")

with open('/tmp/trail_debug.txt', 'w') as f:
    f.write('\n'.join(lines))
print("DONE", flush=True)