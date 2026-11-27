#!/usr/bin/env python3
"""Кеширует детект событий по годам в pickle, затем прогоняет портфельную симуляцию.
Использование:
  python3 cache_events.py            # построить кеш 2025,2026 (один раз, ~13м)
  python3 cache_events.py run        # перезапустить симуляцию из кеша (быстро)
"""
import sys, os, json, pickle, time
import numpy as np

ROOT = '/home/user/projects/tqa-f'
sys.path.insert(0, ROOT)
from strategies.trend_sma.data_provider import load_ticker_bars
from portfolio_fx import detect_events, SPECFILE, BASE_CAP, run_portfolio
from tqa_f.data.forex_specs import SPECS as SPECS_CANON

CACHE = os.path.join(os.path.dirname(__file__), 'ampl_boost', '_evcache')
os.makedirs(CACHE, exist_ok=True)


def build(year):
    specs = json.load(open(SPECFILE))
    fx = {k: v for k, v in specs.items() if v.get('type') == 'fx'}
    data = []
    for tk, sp in sorted(fx.items()):
        bars = load_ticker_bars(tk)
        bars = [b for b in bars if b['ts'].year == year]
        if not bars:
            continue
        p = (SPECS_CANON[tk][1] if tk in SPECS_CANON else (sp.get('point') or 0.0001))
        lev = sp.get('leverage')
        if isinstance(lev, str) and ':' in lev:
            try: leverage = float(lev.split(':')[1])
            except: leverage = 40.0
        elif isinstance(lev, (int, float)) and lev:
            leverage = float(lev)
        else:
            leverage = 40.0
        evs = detect_events(bars, p, sp.get('spread_pts'), sp.get('spread_pct'),
                            sp.get('swap_l') or 0.0, sp.get('swap_s') or 0.0)
        data.append({
            'tk': tk, 'point': p, 'leverage': leverage,
            'ts': np.array([b['ts'].timestamp() for b in bars], dtype='float64'),
            'prc': np.array([b['prc'] for b in bars], dtype='float64'),
            'evs': evs,
        })
    return data


if __name__ == '__main__':
    years = [2025, 2026]
    if len(sys.argv) > 1 and sys.argv[1] == 'run':
        for yr in years:
            fp = os.path.join(CACHE, f'{yr}.pkl')
            if not os.path.exists(fp):
                print(f'[{yr}] no cache, build', file=sys.stderr)
                data = build(yr)
                pickle.dump(data, open(fp, 'wb'))
            else:
                data = pickle.load(open(fp, 'rb'))
            lev = float(np.median([pd['leverage'] for pd in data]))
            t0 = time.time()
            r = run_portfolio(data, 0.3, leverage_default=lev)
            print(f"[{yr}] pairs={len(data)} trades={r['n_trades']} stop={r['n_stop']} "
                  f"final={r['final']:,.0f} roi={r['roi']:.1f}% mdd={r['mdd_pct']:.1f}% lev={lev:.0f} "
                  f"sim={time.time()-t0:.0f}s")
    else:
        for yr in years:
            t0 = time.time()
            data = build(yr)
            pickle.dump(data, open(os.path.join(CACHE, f'{yr}.pkl'), 'wb'))
            print(f'[{yr}] cached pairs={len(data)} time={time.time()-t0:.0f}s', file=sys.stderr)