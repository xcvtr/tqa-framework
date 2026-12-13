#!/usr/bin/env python3
"""Pair stats for H1 fibretr: n/mean/WR/sum in pips, per pair-year."""
import os, sys
os.environ.setdefault('FB_TF', '60min')
os.environ.setdefault('FB_RAT', '3')
os.environ.setdefault('FB_L', '3')
os.environ.setdefault('FB_X', '70')
os.environ.setdefault('FB_ENTRY', 'limit')
sys.argv = [sys.argv[0]]  # block self-run argv parsing in fibretr_mtm_amp

BASE = '/home/user/projects/tqa-f/'
sys.path.insert(0, BASE)
import numpy as np, pandas as pd
import fibretr_mtm_amp as F
from strategies.trend_sma.data_provider import load_ticker_bars

PAIRS = 'eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audjpy,chfjpy,eurgbp,eurjpy,gbpchf,gbpjpy'.split(',')
YEARS = [2022, 2023, 2024, 2025, 2026]
COST = 2.0
OUT = BASE + 'research/h6-fibretr/analysis/pairs_h1.csv'


def pip_of(pair):
    return 0.01 if pair.endswith('jpy') else 0.0001


def run(pair, year):
    """PnL (pips, net of COST) per event: entry e[3], exit = close of last M1 bar before e[2]."""
    bars = load_ticker_bars(pair, f'{year}-01-01', f'{year}-12-31')
    if not bars:
        return []
    ev = F.make_events(pair, F.resample(bars))
    if not ev:
        return []
    s = pd.to_datetime(min(e[1] for e in ev), unit='s').strftime('%Y-%m-%d')
    e_ = pd.to_datetime(max(e[2] for e in ev), unit='s').strftime('%Y-%m-%d')
    m1 = load_ticker_bars(pair, s, e_)
    ts = np.array([int(b['ts'].timestamp()) for b in m1], dtype='int64')
    px = np.array([float(b['prc']) for b in m1])
    pip = pip_of(pair)
    out = []
    for (_, tse, tsx, en, st, hh, ll, side) in ev:
        i = int(np.searchsorted(ts, tsx, side='left')) - 1
        if i < 0:
            continue
        exitpx = px[i]
        out.append(((en - exitpx) if side == 's' else (exitpx - en)) / pip - COST)
    return out


def job(pair, year):
    r = run(pair, year)
    if not r:
        return dict(pair=pair, year=year, n=0, mean_pips=0.0, wr=0.0, sum_pips=0.0)
    a = np.array(r)
    return dict(pair=pair, year=year, n=int(len(a)),
                mean_pips=round(float(a.mean()), 2),
                wr=round(float((a > 0).mean() * 100), 1),
                sum_pips=round(float(a.sum()), 1))


if __name__ == '__main__':
    from concurrent.futures import ProcessPoolExecutor
    rows = []
    with ProcessPoolExecutor(max_workers=int(os.environ.get('NPROC', '5'))) as ex:
        futs = {ex.submit(job, p, y): (p, y) for p in PAIRS for y in YEARS}
        for fu, (p, y) in futs.items():
            try:
                r = fu.result()
            except Exception as exc:
                print(f'ERR {p} {y}: {type(exc).__name__}: {exc}', flush=True)
                continue
            rows.append(r)
            print('done', p, y, r, flush=True)
    df = pd.DataFrame(rows, columns=['pair', 'year', 'n', 'mean_pips', 'wr', 'sum_pips'])
    df = df.sort_values(['pair', 'year']).reset_index(drop=True)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    df.to_csv(OUT, index=False)
    print('saved', OUT, len(df), 'rows')
