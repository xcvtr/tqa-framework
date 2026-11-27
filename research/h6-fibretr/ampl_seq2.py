#!/usr/bin/env python3
"""H6-fibretr seq, оптимизированный цикл: переиспользует accumulate rmax/rmin.
Порядок: лёгкие пары сначала, audusd последним. Пишет ptrades/<pair>.json
"""
import sys, json, time, os
from datetime import timezone
import numpy as np

sys.path.insert(0, '/home/user/projects/tqa-f')
from strategies.trend_sma.data_provider import load_ticker_bars
from strategies.fibretr.detect import detect, atr_series
from tqa_f.data.forex_specs import SPECS, to_usd, QUOTE_RATE

# порядок: последняя = audusd (самая медленная)
PAIRS = ['nzdusd','usdchf','eurgbp','usdcad','eurjpy','gbpjpy','audjpy',
         'euraud','gbpusd','usdjpy','eurusd','xauusd','audusd']
PIP = {'usdjpy':0.01,'audjpy':0.01,'gbpjpy':0.01,'eurjpy':0.01,'xauusd':0.01}
X, ENTRY, L, RAT, ATR_N = 70, 'both', 5, 4.0, 14
OUTDIR = '/home/user/projects/tqa-f/research/h6-fibretr/ptrades'
RATE_BARS = {}  # symbol -> (ts, cl) для конверсии quote->USD

def ps(p): return PIP.get(p, 0.0001)
def pip_cost_usd(pair, rate):
    """Стоимость 1 пункта в USD: contract*pip (в КОТИРУЕМОЙ валюте) -> to_usd."""
    s = SPECS[pair]; contract, pip = s[0], s[2]
    quote = pair[3:].upper()  # котируемая валюта
    return contract * pip * to_usd(quote, rate)

def run_pair(tk):
    t0 = time.time()
    bars = load_ticker_bars(tk, '2019-01-01', '2026-12-31')
    if not bars:
        return {'pair': tk, 'error': 'nodata'}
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
        end_ep = int(e['sess_end_ts'].replace(tzinfo=timezone.utc).timestamp())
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
        quote_r = tk[3:].upper(); rate = 1.0
        if quote_r != 'USD':
            sym_r, _ = QUOTE_RATE[quote_r]
            tsr, clr = RATE_BARS[sym_r]
            jr = min(int(np.searchsorted(tsr, ts[t], side='left')), len(clr) - 1)
            rate = float(clr[jr])
        cost = pip_cost_usd(tk, rate); atr0 = float(atr[t])
        if not np.isfinite(atr0) or atr0 <= 0: atr0 = 0.0001
        e_ts = int(ts[end_idx]); end_px = cl[end_idx]
        def usd_of(px): return ((px - entry_px) * ddir / p - spread) * cost
        bu = usd_of(end_px)
        base.append((e_ts, round(bu, 4)))
        # trail по сегменту [pos+1..end_idx]: переиспользуем накопления с pos+1
        seg_i = t + 1 + pos + 1  # абсолютный индекс первого бара после входа
        if seg_i > end_idx:
            trail.append((e_ts, round(bu, 4))); pyr.append((e_ts, round(bu, 4))); continue
        seg_lo = lo[seg_i:end_idx + 1]; seg_hi = hi[seg_i:end_idx + 1]
        px_out, exit_i = end_px, end_idx
        if ddir == 1:
            runmax = np.maximum.accumulate(seg_hi)
            act = runmax - entry_px >= 1.0 * atr0
            if act.any():
                hit = act & (seg_lo <= runmax - 2.0 * atr0)
                if hit.any():
                    i = int(np.argmax(hit)); px_out = runmax[i] - 2.0 * atr0; exit_i = seg_i + i
        else:
            runmin = np.minimum.accumulate(seg_lo)
            act = entry_px - runmin >= 1.0 * atr0
            if act.any():
                hit = act & (seg_hi >= runmin + 2.0 * atr0)
                if hit.any():
                    i = int(np.argmax(hit)); px_out = runmin[i] + 2.0 * atr0; exit_i = seg_i + i
        trail.append((int(ts[exit_i]), round(usd_of(px_out), 4)))
        # pyr
        if ddir == 1: maxgain = float(np.max(seg_hi)) - entry_px
        else: maxgain = entry_px - float(np.min(seg_lo))
        nadd = min(2, int(maxgain // (0.5 * atr0)) if maxgain > 0 else 0)
        pnl = 0.0
        for k in range(nadd + 1):
            epx_k = entry_px + k * 0.5 * atr0 if ddir == 1 else entry_px - k * 0.5 * atr0
            pnl += ((end_px - epx_k) * ddir / p - spread) * cost
        pyr.append((e_ts, round(pnl, 4)))
    return {'pair': tk, 'base': base, 'trail': trail, 'pyr': pyr,
            't_total': round(time.time() - t0, 1)}

def main():
    os.makedirs(OUTDIR, exist_ok=True)
    t0 = time.time()
    # rate-пары для конверсии quote->USD (котируемые валюты наших пар)
    for sym_r in sorted({QUOTE_RATE[tk[3:].upper()][0] for tk in PAIRS if tk[3:] != 'usd'}):
        b = load_ticker_bars(sym_r, '2019-01-01', '2026-12-31')
        RATE_BARS[sym_r] = (np.array([int(x['ts'].timestamp()) for x in b], dtype='int64'),
                            np.array([x['prc'] for x in b], dtype='float64'))
        print(f'[rate] {sym_r} loaded', flush=True)
    done = {f[:-5] for f in os.listdir(OUTDIR) if f.endswith('.json')}
    for tk in PAIRS:
        if tk in done:
            print(f'[{tk}] SKIP', flush=True); continue
        print(f'[{tk}] start load', flush=True)
        lt = time.time()
        r = run_pair(tk)
        with open(f'{OUTDIR}/{tk}.json', 'w') as f:
            json.dump(r, f)
        print(f'[{tk}] n_base={len(r.get("base", []))} t={time.time()-lt:.0f}s tot={time.time()-t0:.0f}s', flush=True)
    print('ALL_DONE', round(time.time() - t0, 1), 's', flush=True)

if __name__ == '__main__':
    main()