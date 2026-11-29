#!/usr/bin/env python3
"""H6-fibretr на M15 — та же стратегия, но импульс/ATR/лимитка на 15m-барах
(ресемпл M1->15m, как в grid_v3_causal; o=first,h=max,l=min,c=last).
Выход — по-прежнему конец сессии (0/8/13/22 UTC). М1-канон (fibretr_backtest)
не трогаем. Цель: сравнить "откат (grid) vs продолжение (fibretr-M15)" на 2026.

Usage:
    PYTHONPATH=. python3 scripts/fibretr_backtest_m15.py \
        --start 2019-01-01 --end 2026-12-31 --tickers eurusd,gbpusd --X 70 \
        --entry both --L 5 --rat 4 --tf 15min
Output: results/fibretr_m15_trades_<tag>.csv, results/fibretr_m15_summary_<tag>.json
"""
import argparse
import json
import os
import sys

sys.path.insert(0, '/home/user/projects/tqa-f')

import numpy as np
import pandas as pd

from strategies.trend_sma.data_provider import load_ticker_bars
from strategies.fibretr.detect import detect

PIP = {'usdjpy': 0.01, 'audjpy': 0.01, 'gbpjpy': 0.01, 'eurjpy': 0.01, 'xauusd': 0.01}
COMMISSION = {'eurusd': 1.0, 'gbpusd': 1.0, 'usdchf': 1.0, 'usdcad': 1.0, 'audusd': 1.0,
              'usdjpy': 0.6, 'audjpy': 2.0, 'gbpjpy': 2.0, 'eurjpy': 2.0, 'eurgbp': 2.0,
              'euraud': 2.0, 'nzdusd': 2.0, 'xauusd': 35.0}


def pip_size(p):
    return PIP.get(p, 0.0001)


def tstat(vals):
    v = np.asarray(vals, dtype=float)
    v = v[~np.isnan(v)]
    n = len(v)
    if n < 2:
        return 0.0
    m = float(np.mean(v))
    sd = float(np.std(v, ddof=1))
    if sd <= 0:
        return 0.0
    return m / (sd / np.sqrt(n))


def resample_m1_to_tf(bars, tf='15min'):
    """M1 бары -> 15m (или иной tf) в том же словарном формате dict[ts,opn,hi,lo,prc].
    o=first, h=max, l=min, c=last по окну tf. Dropna (неполные окна на краях)."""
    if not bars:
        return []
    df = pd.DataFrame([{'ts': b['ts'], 'o': b['opn'], 'h': b['hi'],
                        'l': b['lo'], 'c': b['prc']} for b in bars]).set_index('ts')
    out = pd.DataFrame({
        'o': df['o'].resample(tf).first().dropna(),
        'h': df['h'].resample(tf).max().dropna(),
        'l': df['l'].resample(tf).min().dropna(),
        'c': df['c'].resample(tf).last().dropna(),
    }).dropna()
    return [{'ts': ts, 'opn': float(o), 'hi': float(h), 'lo': float(l), 'prc': float(c)}
            for ts, o, h, l, c in zip(out.index, out['o'], out['h'], out['l'], out['c'])]


def run_pair(pair, bars, X, entry, L, rat, atr_n):
    if not bars:
        return pd.DataFrame(), pd.DataFrame()
    events = detect(bars, {'X': X, 'entry': entry, 'L': L, 'rat': rat, 'atr_n': atr_n})
    if not events:
        return pd.DataFrame(), pd.DataFrame()

    ts = np.array([int(b['ts'].timestamp()) for b in bars], dtype='int64')
    hi = np.array([b['hi'] for b in bars], dtype='float64')
    lo = np.array([b['lo'] for b in bars], dtype='float64')
    cl = np.array([b['prc'] for b in bars], dtype='float64')
    op = np.array([b['opn'] for b in bars], dtype='float64')
    ps = pip_size(pair)
    comm = COMMISSION.get(pair, 1.0)

    trade_rows = []
    baseline_rows = []
    for e in events:
        t = int(e['idx_impulse'])
        if t < 0 or t >= len(cl) - 1:
            continue
        ddir = 1 if e['direction'] == 'LONG' else -1
        hh, ll = float(e['hh']), float(e['ll'])
        if not (np.isfinite(hh) and np.isfinite(ll)) or hh <= ll:
            continue
        end_dt = e['sess_end_ts']
        end_ep = int(end_dt.replace(tzinfo=__import__('datetime').timezone.utc).timestamp())
        end_idx = int(np.searchsorted(ts, end_ep, side='left')) - 1
        if end_idx <= t:
            continue
        w = slice(t + 1, end_idx + 1)
        rmin = np.minimum.accumulate(lo[w])
        rmax = np.maximum.accumulate(hi[w])
        exit_px = cl[end_idx]
        year = int(end_dt.year)
        block10 = int(ts[t] // 86400 // 10)

        base_gross = (exit_px - op[t + 1]) * ddir / ps
        baseline_rows.append((pair, year, block10, L, rat, ddir, base_gross - comm))

        f = X / 100.0
        rng = hh - ll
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

        filled = False
        entry_px = np.nan
        pos = -1
        if entry == 'limit' and lim_ok:
            filled, entry_px, pos = True, lvl, lim_pos
        elif entry == 'breakout' and bo_ok:
            filled, entry_px, pos = True, (hh if ddir == 1 else ll), bo_pos
        elif entry == 'both':
            if lim_ok:
                filled, entry_px, pos = True, lvl, lim_pos
            elif bo_ok:
                filled, entry_px, pos = True, (hh if ddir == 1 else ll), bo_pos
        if not filled:
            continue
        gross = (exit_px - entry_px) * ddir / ps
        trade_rows.append((pair, year, block10, L, rat, ddir, X, entry,
                           gross - comm, t + 1 + pos, end_idx, float(entry_px),
                           float(lvl), float(hh), float(ll)))

    trades = pd.DataFrame(trade_rows,
                          columns=['pair', 'year', 'block10', 'L', 'rat', 'dir', 'X',
                                   'entry', 'net_pips', 'g_entry', 'g_exit', 'entry_px',
                                   'lvl', 'hh', 'll'])
    baseline = pd.DataFrame(baseline_rows,
                            columns=['pair', 'year', 'block10', 'L', 'rat', 'dir', 'base_net_pips'])
    return trades, baseline


def agg(sub_trades, sub_base):
    n = len(sub_trades)
    if n == 0:
        return None
    mean = float(sub_trades.net_pips.mean())
    wr = float((sub_trades.net_pips > 0).mean())
    pm = sub_trades.groupby('pair').net_pips.mean()
    cross = int((pm > 0).sum())
    t = tstat(sub_trades.groupby(['pair', 'block10']).net_pips.sum().values)
    base = float(sub_base.base_net_pips.mean()) if len(sub_base) else np.nan
    net_pct = (mean - base) / abs(base) * 100 if base and abs(base) > 1e-9 else np.nan
    return dict(n=n, mean=mean, wr=wr, cross=cross, t=t, base=base, net_pct=net_pct)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--start', required=True)
    ap.add_argument('--end', required=True)
    ap.add_argument('--tickers', required=True)
    ap.add_argument('--X', type=int, default=70)
    ap.add_argument('--entry', default='both')
    ap.add_argument('--L', type=int, default=5)
    ap.add_argument('--rat', type=float, default=4.0)
    ap.add_argument('--atr_n', type=int, default=14)
    ap.add_argument('--tf', default='15min')
    args = ap.parse_args()

    tickers = [t.strip().lower() for t in args.tickers.split(',')]
    os.makedirs('/home/user/projects/tqa-f/results', exist_ok=True)
    tag = f'{args.start}_{args.end}'
    all_trades = []
    all_base = []
    per_ticker = {}

    for tk in tickers:
        print(f'load {tk} {args.start}..{args.end}', flush=True)
        bars = load_ticker_bars(tk, args.start, args.end)
        print(f'  m1={len(bars)}', flush=True)
        bars15 = resample_m1_to_tf(bars, args.tf)
        print(f'  {args.tf}={len(bars15)}', flush=True)
        tr, base = run_pair(tk, bars15, args.X, args.entry, args.L, args.rat, args.atr_n)
        print(f'  trades={len(tr)} baseline={len(base)}', flush=True)
        all_trades.append(tr)
        all_base.append(base)
        per_ticker[tk] = {'m1': len(bars), 'resampled': len(bars15), 'trades': len(tr), 'baseline': len(base)}

    trades = pd.concat(all_trades, ignore_index=True) if all_trades else pd.DataFrame()
    baseline = pd.concat(all_base, ignore_index=True) if all_base else pd.DataFrame()

    trades.to_csv(f'/home/user/projects/tqa-f/results/fibretr_m15_trades_{tag}.csv', index=False)
    baseline.to_csv(f'/home/user/projects/tqa-f/results/fibretr_m15_baseline_{tag}.csv', index=False)

    res = agg(trades, baseline) if len(trades) else None
    base_res = dict(n=len(baseline),
                    mean=float(baseline.base_net_pips.mean()) if len(baseline) else np.nan,
                    wr=float((baseline.base_net_pips > 0).mean()) if len(baseline) else np.nan,
                    cross=int((baseline.groupby('pair').base_net_pips.mean() > 0).sum()) if len(baseline) else 0,
                    t=tstat(baseline.groupby(['pair', 'block10']).base_net_pips.sum().values) if len(baseline) else 0.0)

    oos = train = None
    if len(trades):
        tr_train = trades[trades.year <= 2023]
        tr_oos = trades[trades.year >= 2024]
        bs_train = baseline[baseline.year <= 2023]
        bs_oos = baseline[baseline.year >= 2024]
        train = agg(tr_train, bs_train)
        oos = agg(tr_oos, bs_oos)

    summary = {
        'start': args.start, 'end': args.end, 'X': args.X, 'entry': args.entry,
        'L': args.L, 'rat': args.rat, 'atr_n': args.atr_n, 'tf': args.tf, 'tickers': tickers,
        'per_ticker': per_ticker,
        'n_trades_total': int(len(trades)),
        'n_baseline_total': int(len(baseline)),
        'full': res, 'base': base_res,
        'train': train, 'oos': oos,
        'by_year': dict(trades.groupby('year').net_pips.sum().astype(float)) if len(trades) else {},
        'by_pair': dict(trades.groupby('pair').net_pips.mean().astype(float)) if len(trades) else {},
    }
    with open(f'/home/user/projects/tqa-f/results/fibretr_m15_summary_{tag}.json', 'w') as f:
        json.dump(summary, f, indent=1)
    print('=== SUMMARY ===', flush=True)
    print('baseline:', base_res, flush=True)
    print('full:', res, flush=True)
    print('train:', train, flush=True)
    print('oos:', oos, flush=True)
    print('by_year:', summary['by_year'], flush=True)
    print('by_pair:', summary['by_pair'], flush=True)
    print('DONE', flush=True)


if __name__ == '__main__':
    main()