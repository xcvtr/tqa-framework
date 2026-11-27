#!/usr/bin/env python3
"""H6-fibretr: 13 пар, последовательно (один процесс), пишет ptrades/<pair>.json.
base / trail_1.0_2.0 / pyr_0.5_2, спред AlfaForex round-trip."""
import sys, json, time
from datetime import timezone
import numpy as np

sys.path.insert(0, '/home/user/projects/tqa-f')
from strategies.trend_sma.data_provider import load_ticker_bars
from strategies.fibretr.detect import detect, atr_series
from tqa_f.data.forex_specs import SPECS, QUOTE_MAP

PAIRS = ['audusd','audjpy','eurgbp','eurjpy','eurusd','gbpjpy','gbpusd',
         'usdcad','usdchf','usdjpy','nzdusd','euraud','xauusd']
PIP = {p: (0.01 if p in ('usdjpy','audjpy','gbpjpy','eurjpy','xauusd') else 0.0001)
       for p in PAIRS}
X, ENTRY, L, RAT, ATR_N = 70, 'both', 5, 4.0, 14
OUTDIR = '/home/user/projects/tqa-f/research/h6-fibretr/ptrades'

def ps(p): return PIP[p]
def pip_cost_usd(pair, prc):
    s = SPECS[pair]; contract = s[0]; pip = ps(pair)
    quote = QUOTE_MAP.get(pair, 'USD')
    cvt = 1.0
    if quote != 'USD':
        cvt = prc if pair[3:] == 'USD' else (1.0 / prc if prc > 0 else float('nan'))
    return contract * pip * cvt

def run_pair(tk, bars):
    events = detect(bars, {'X': X, 'entry': ENTRY, 'L': L, 'rat': RAT, 'atr_n': ATR_N})
    ts = np.array([int(b['ts'].timestamp()) for b in bars], dtype='int64')
    hi = np.array([b['hi'] for b in bars], dtype='float64')
    lo = np.array([b['lo'] for b in bars], dtype='float64')
    cl = np.array([b['prc'] for b in bars], dtype='float64')
    p = ps(tk); spread = float(SPECS[tk][3])
    atr = atr_series(bars, ATR_N)
    base = []; trail = []; pyr = []
    for e in events:
        t = int(e['idx_impulse'])
        if t < 0 or t >= len(cl) - 1: continue
        ddir = 1 if e['direction'] == 'LONG' else -1
        hh, ll = float(e['hh']), float(e['ll'])
        if not (np.isfinite(hh) and np.isfinite(ll)) or hh <= ll: continue
        end_dt = e['sess_end_ts']
        end_ep = int(end_dt.replace(tzinfo=timezone.utc).timestamp())
        end_idx = int(np.searchsorted(ts, end_ep, side='left')) - 1
        if end_idx <= t: continue
        w = slice(t + 1, end_idx + 1)
        rmin = np.minimum.accumulate(lo[w]); rmax = np.maximum.accumulate(hi[w])
        f = X / 100.0; rng = hh - ll
        lvl = hh - f * rng if ddir == 1 else ll + f * rng
        if ddir == 1:
            lim_pos = int(np.searchsorted(-rmin, -lvl, side='left'))
            lim_ok = lim_pos < len(rmin) and rmin[lim_pos] <= lvl
            bo_pos = int(np.searchsorted(rmax, hh, side='right'))
            bo_ok = bo_pos < len(rmax) and rmax[bo_pos] > hh
        else:
            lim_pos = int(np.searchsorted(rmax, lvl, side='left'))
            lim_ok = lim_pos < len(rmax) and rmax[lim_pos] >= lvl
            bo_pos = int(np.searchsorted(-rmin, -ll, side='right'))
            bo_ok = bo_pos < len(rmin) and rmin[bo_pos] < ll
        if not (lim_ok or bo_ok): continue
        pos = lim_pos if lim_ok else bo_pos
        entry_px = lvl if lim_ok else (hh if ddir == 1 else ll)
        cost = pip_cost_usd(tk, entry_px)
        atr0 = float(atr[t]) if np.isfinite(atr[t]) else float(atr[end_idx])
        if not np.isfinite(atr0) or atr0 <= 0: atr0 = 0.0001
        e_ts = int(ts[end_idx])
        def usd_of(px):
            return ((px - entry_px) * ddir / p - spread) * cost
        bu = usd_of(cl[end_idx])
        base.append((e_ts, round(bu, 4)))
        seg_lo = lo[pos + 1:end_idx + 1]; seg_hi = hi[pos + 1:end_idx + 1]
        if len(seg_lo) == 0:
            trail.append((e_ts, round(bu, 4))); pyr.append((e_ts, round(bu, 4)))
            continue
        # TRAIL act=1.0, trail=2.0
        px_out, exit_i = cl[end_idx], end_idx
        if ddir == 1:
            runmax = np.maximum.accumulate(seg_hi)
            act = runmax - entry_px >= 1.0 * atr0
            if act.any():
                hit = act & (seg_lo <= runmax - 2.0 * atr0)
                if hit.any():
                    i = int(np.argmax(hit)); px_out = runmax[i] - 2.0 * atr0; exit_i = pos + 1 + i
        else:
            runmin = np.minimum.accumulate(seg_lo)
            act = entry_px - runmin >= 1.0 * atr0
            if act.any():
                hit = act & (seg_hi >= runmin + 2.0 * atr0)
                if hit.any():
                    i = int(np.argmax(hit)); px_out = runmin[i] + 2.0 * atr0; exit_i = pos + 1 + i
        trail.append((int(ts[exit_i]), round(usd_of(px_out), 4)))
        # PYR P=0.5,N=2
        if ddir == 1:
            rm2 = np.maximum.accumulate(seg_hi); maxgain = float(rm2[-1]) - entry_px
        else:
            rm2 = np.minimum.accumulate(seg_lo); maxgain = entry_px - float(rm2[-1])
        nadd = min(2, int(maxgain // (0.5 * atr0)) if maxgain > 0 else 0)
        pnl_usd = 0.0
        for k in range(nadd + 1):
            epx_k = entry_px + k * 0.5 * atr0 if ddir == 1 else entry_px - k * 0.5 * atr0
            pnl_usd += ((cl[end_idx] - epx_k) * ddir / p - spread) * cost
        pyr.append((e_ts, round(pnl_usd, 4)))
    return {'pair': tk, 'base': base, 'trail': trail, 'pyr': pyr}

def main():
    import os
    os.makedirs(OUTDIR, exist_ok=True)
    t0 = time.time()
    done = {f[:-5] for f in os.listdir(OUTDIR) if f.endswith('.json')}
    for tk in PAIRS:
        if tk in done:
            print(f'[{tk}] SKIP (already done)', flush=True); continue
        print(f'[{tk}] load', flush=True)
        lt = time.time()
        bars = load_ticker_bars(tk, '2019-01-01', '2026-12-31')
        if not bars:
            print(f'[{tk}] E: no data', flush=True); continue
        r = run_pair(tk, bars)
        r['t_load'] = round(time.time() - lt, 1)
        r['t_total'] = round(time.time() - t0, 1)
        with open(f'{OUTDIR}/{tk}.json', 'w') as f:
            json.dump(r, f)
        print(f'[{tk}] n_base={len(r["base"])} -> DONE tot={r["t_total"]}s', flush=True)
    print('ALL_DONE', round(time.time()-t0,1), 's', flush=True)

if __name__ == '__main__':
    main()