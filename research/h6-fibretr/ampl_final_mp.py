#!/usr/bin/env python3
"""H6-fibretr: base / trail_1.0_2.0 / pyr_0.5_2, 13 пар, спред AlfaForex round-trip.
Распараллеливание по парам через multiprocessing.Pool.
"""
import sys, json, time
from datetime import timezone
from multiprocessing import Pool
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
GO = 723130.0
OUT = '/home/user/projects/tqa-f/research/h6-fibretr/ampl_final.json'
CONFIGS = ['base', 'trail', 'pyr']

def ps(p): return PIP[p]

def pip_cost_usd(pair, prc):
    s = SPECS[pair]; contract = s[0]; pip = ps(pair)
    quote = QUOTE_MAP.get(pair, 'USD')
    cvt = 1.0
    if quote != 'USD':
        cvt = prc if pair[3:] == 'USD' else (1.0 / prc if prc > 0 else float('nan'))
    return contract * pip * cvt

def tstat(vals):
    v = np.asarray(vals, dtype=float); v = v[np.isfinite(v)]
    if len(v) < 2: return 0.0
    m = float(np.mean(v)); sd = float(np.std(v, ddof=1))
    return 0.0 if sd <= 0 else m / (sd / np.sqrt(len(v)))

def run_pair(tk):
    t0 = time.time()
    bars = load_ticker_bars(tk, '2019-01-01', '2026-12-31')
    if not bars:
        print(f'[{tk}] NO DATA', flush=True)
        return tk, None
    lt = time.time()
    events = detect(bars, {'X': X, 'entry': ENTRY, 'L': L, 'rat': RAT, 'atr_n': ATR_N})
    dt = time.time()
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
        def usd_single(px_out):
            return ((px_out - entry_px) * ddir / p - spread) * cost
        bu = usd_single(cl[end_idx])
        base.append((tk, entry_px, e_ts, bu))
        seg_lo = lo[pos + 1:end_idx + 1]; seg_hi = hi[pos + 1:end_idx + 1]
        if len(seg_lo) == 0:
            trail.append((tk, entry_px, e_ts, bu)); pyr.append((tk, entry_px, e_ts, bu))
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
        trail.append((tk, entry_px, int(ts[exit_i]), usd_single(px_out)))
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
        pyr.append((tk, entry_px, e_ts, pnl_usd))
    print(f'[{tk}] bars={len(bars)} load={lt-t0:.0f}s ev={len(events)} detect={dt-lt:.0f}s proc={time.time()-dt:.0f}s', flush=True)
    return tk, {'base': base, 'trail': trail, 'pyr': pyr}


def main():
    t0 = time.time()
    with Pool(8) as pool:
        results = list(pool.imap_unordered(run_pair, PAIRS))
    all_rows = {c: [] for c in CONFIGS}
    per_pair = {c: {} for c in CONFIGS}
    for tk, r in results:
        if not r: continue
        for c in CONFIGS:
            all_rows[c].extend(r[c])
            vals = np.array([u for _, _, _, u in r[c]])
            per_pair[c][tk] = float(vals.mean()) if len(vals) else float('nan')
    out = {'period': '2019-01-01..2026-12-31', 'pairs': PAIRS, 'go_usd': GO, 'configs': {}}
    for c in CONFIGS:
        rows = all_rows[c]
        if not rows:
            out['configs'][c] = {'n': 0}; continue
        rows_sorted = sorted(rows, key=lambda x: x[2])
        pnl = np.array([u for _, _, _, u in rows_sorted], dtype=float)
        ec = np.cumsum(pnl)
        mdd_usd = float((np.maximum.accumulate(ec) - ec).max())
        ppm = np.array([per_pair[c][p] for p in PAIRS if p in per_pair[c]])
        out['configs'][c] = {
            'n': int(len(pnl)), 'mean_usd': round(float(pnl.mean()), 2),
            'sum_usd': round(float(pnl.sum()), 0), 'wr': round(float((pnl > 0).mean()), 4),
            'cross': int((ppm > 0).sum()), 't': round(tstat(ppm), 2),
            'mdd_usd': round(mdd_usd, 0), 'roi_pct': round(float(pnl.sum()) / GO * 100.0, 2),
            'by_pair': {p: round(per_pair[c][p], 2) for p in PAIRS}}
    mp = {}
    for tk in PAIRS:
        ppl = [u / pip_cost_usd(tk, ep) for (_, ep, _, u) in all_rows['base'] if _ == tk]
        mp[tk] = round(float(np.mean(ppl)), 3) if ppl else None
    out['mean_pips_base'] = mp
    out['t_total'] = round(time.time() - t0, 1)
    with open(OUT, 'w') as fp:
        json.dump(out, fp, indent=1)
    print('=== RESULT ===', flush=True)
    for c in CONFIGS:
        d = out['configs'][c]
        if d.get('n', 0) == 0:
            print(c, 'empty'); continue
        print(f"{c:6s} n={d['n']:>8d} mean=${d['mean_usd']:>10.2f} sum=${d['sum_usd']:>14,.0f} "
              f"wr={d['wr']:.3f} cross={d['cross']}/13 t={d['t']:.2f} mdd=${d['mdd_usd']:>12,.0f} roi={d['roi_pct']:.1f}%", flush=True)
    print('mean_pips_base:', mp, flush=True)
    print('total', out['t_total'], 's ->', OUT, flush=True)

if __name__ == '__main__':
    # fix: usd_single needs ddir/p/cost/entry_px in closure per-trade
    main()