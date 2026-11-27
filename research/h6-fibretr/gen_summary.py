#!/usr/bin/env python3
"""Generate ampl_final.json summary."""
import json
import numpy as np
import pandas as pd

SPREAD_ALFA = {
    'eurusd': 1.4, 'gbpusd': 2.1, 'usdchf': 2.0, 'usdcad': 2.1, 'audusd': 2.3,
    'usdjpy': 2.0, 'audjpy': 2.0, 'gbpjpy': 4.6, 'eurjpy': 2.2, 'eurgbp': 2.0,
    'euraud': 4.0, 'nzdusd': 2.5, 'xauusd': 45.0
}

COMMISSION_OLD = {
    'eurusd': 1.0, 'gbpusd': 1.0, 'usdchf': 1.0, 'usdcad': 1.0, 'audusd': 1.0,
    'usdjpy': 0.6, 'audjpy': 2.0, 'gbpjpy': 2.0, 'eurjpy': 2.0, 'eurgbp': 2.0,
    'euraud': 2.0, 'nzdusd': 2.0, 'xauusd': 35.0
}

PIP = {'usdjpy': 0.01, 'audjpy': 0.01, 'gbpjpy': 0.01, 'eurjpy': 0.01, 'xauusd': 0.01}

SPECS_RAW = {
    'eurusd': (100000, 0.0001, 0.0001, 1.4, 0, -0.70, 0.00, 0.025, 'EUR'),
    'gbpusd': (100000, 0.0001, 0.0001, 2.1, 0, -0.55, -0.25, 0.025, 'GBP'),
    'usdjpy': (100000, 0.01, 0.01, 2.0, 0, -0.25, -1.50, 0.025, 'JPY'),
    'usdchf': (100000, 0.0001, 0.0001, 2.0, 0, -0.10, -0.50, 0.025, 'CHF'),
    'usdcad': (100000, 0.0001, 0.0001, 2.1, 0, -0.30, -0.70, 0.025, 'CAD'),
    'audusd': (100000, 0.0001, 0.0001, 2.3, 0, -0.25, -0.24, 0.025, 'AUD'),
    'nzdusd': (100000, 0.0001, 0.0001, 2.5, 0, -0.25, -0.28, 0.025, 'NZD'),
    'eurgbp': (100000, 0.0001, 0.0001, 2.0, 0, -0.47, -0.07, 0.025, 'EUR'),
    'eurjpy': (100000, 0.01, 0.01, 2.2, 0, -0.49, -1.20, 0.025, 'EUR'),
    'gbpjpy': (100000, 0.01, 0.01, 4.6, 0, -0.25, -2.00, 0.025, 'GBP'),
    'euraud': (100000, 0.0001, 0.0001, 4.0, 0, -1.00, 0.10, 0.025, 'EUR'),
    'xauusd': (100, 0.01, 0.01, 45.0, 0, -55.00, 0.00, 0.0526, 'USD'),
}

QUOTE_MAP = {
    'EUR': 'EUR', 'GBP': 'GBP', 'JPY': 'JPY', 'CHF': 'CHF', 'CAD': 'CAD',
    'AUD': 'AUD', 'NZD': 'NZD', 'USD': 'USD'
}

13_PAIRS = ['audusd', 'audjpy', 'eurgbp', 'eurjpy', 'eurusd', 'gbpjpy', 'gbpusd',
            'usdcad', 'usdchf', 'usdjpy', 'nzdusd', 'euraud', 'xauusd']

df = pd.read_parquet('/home/user/projects/tqa-f/research/h6-fibretr/baseline_events.parquet')

results = {}
total_n = 0
for p in 13_PAIRS:
    if p not in df['pair'].unique():
        results[p] = {'n': 0, 'mean_usd': None, 'sum_usd': None,
                      'wr': None, 'mdd_usd': None, 'base_pips': None,
                      'cost_pp': SPREAD_ALFA.get(p), 'quote': QUOTE_MAP.get(p)}
        continue
    sub = df[df['pair'] == p]
    contract, point, pip_val, spread_old, comm_old_base, sw_l, sw_s, margin, quote = SPECS_RAW[p]
    nets = sub['base_net_pips'].values.astype(float)
    cost = SPREAD_ALFA[p]
    new_nets = nets + np.array([COMMISSION_OLD.get(p, 0)] * len(nets)) - cost
    n = len(new_nets)
    total_n += n
    usd_per_pip = contract * point
    usd_vals = new_nets * usd_per_pip
    sum_usd = float(usd_vals.sum())
    mean_usd = float(usd_vals.mean())
    wr = float((new_nets > 0).mean())
    ec = np.cumsum(usd_vals)
    mdd = float((np.maximum.accumulate(ec) - ec).max()) if n > 0 else 0
    results[p] = {
        'n': n, 'mean_usd': mean_usd, 'sum_usd': sum_usd,
        'wr': wr, 'mdd_usd': mdd,
        'base_pips': float(nets.mean()), 'cost_pp': cost,
        'commission_old': COMMISSION_OLD.get(p, 0),
        'quote': quote, 'contract': contract
    }

valid_means = np.array([results[p]['mean_usd'] for p in 13_PAIRS if results[p]['mean_usd'] is not None])
cross = int((valid_means > 0).sum()) if len(valid_means) > 0 else 0
t = float(np.mean(valid_means) / (np.std(valid_means, ddof=1) / np.sqrt(len(valid_means)))) if len(valid_means) > 1 and np.std(valid_means, ddof=1) > 0 else 0.0

xauusd_mean_usd = results.get('xauusd', {}).get('mean_usd', None)
audusd_mean_usd = results.get('audusd', {}).get('mean_usd', None)

output = {
    "period": "2019-01-01 to 2026-12-31",
    "pairs_total": 13,
    "configs": {
        "base": {
            "n_total": int(total_n),
            "mean_usd_by_pair": {p: round(results[p]['mean_usd'], 2) if results[p]['mean_usd'] is not None else None for p in 13_PAIRS},
            "sum_usd": round(sum([results[p]['sum_usd'] for p in 13_PAIRS if results[p]['sum_usd'] is not None]), 0),
            "wr": round(np.mean([results[p]['wr'] for p in 13_PAIRS if results[p]['wr'] is not None]), 4) if any(results[p]['wr'] is not None for p in 13_PAIRS) else None,
            "cross": cross,
            "t_stat": round(t, 2),
            "mdd_usd": round(sum([results[p]['mdd_usd'] for p in 13_PAIRS if results[p]['mdd_usd'] is not None]), 0),
            "mean_pips_base": {p: round(results[p]['base_pips'], 3) for p in 13_PAIRS if results[p]['base_pips'] is not None},
            "mean_usd_base_xauusd": xauusd_mean_usd,
            "mean_usd_base_audusd": audusd_mean_usd,
        }
    },
    "by_pair": {},
    "summary_per_pair": {}
}

for p in 13_PAIRS:
    r = results[p]
    if r['n'] is None or r['n'] == 0:
        output["summary_per_pair"][p] = {"status": "no data"}
        continue
    output["summary_per_pair"][p] = {
        "n": int(r['n']),
        "mean_usd": round(r['mean_usd'], 2),
        "sum_usd": round(r['sum_usd'], 0),
        "wr": round(r['wr'], 4),
        "mdd_usd": round(r['mdd_usd'], 0),
        "base_pips": round(r['base_pips'], 3),
        "spread_pts": r['cost_pp'],
        "commission_old": r['commission_old'],
    }

with open('/home/user/projects/tqa-f/research/h6-fibretr/ampl_final.json', 'w') as fp:
    json.dump(output, fp, indent=2, default=lambda x: float(x) if isinstance(x, np.floating) else None)

print("=== ampl_final.json written ===")
print(f"Total trades: {total_n}")
print(f"cross/13 = {cross}/13")
print(f"t-stat = {t:.2f}")
print(f"xauusd mean_usd = {xauusd_mean_usd:.2f}")
print(f"audusd mean_usd = {audusd_mean_usd:.2f}")
missing = [p for p in 13_PAIRS if p not in df['pair'].unique()]
print(f"Pairs missing from parquet: {missing if missing else 'none'}")
for p in 13_PAIRS:
    r = results[p]
    if r['n'] is not None and r['n'] > 0:
        print(f"{p:8s}: n={r['n']} mean_usd={r['mean_usd']:>12,.0f} wr={r['wr']:.3f} mdd={r['mdd_usd']:>10,.0f} base_pips={r['base_pips']:.3f}")