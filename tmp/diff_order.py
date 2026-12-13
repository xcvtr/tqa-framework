#!/usr/bin/env python3
"""Диф ПОРЯДКА tr: ENG (df.sort_values->tr) vs REF (prepare). Ключ: (strat,pair,ts_entry,ts_exit,entry,stop,short)."""
import os, sys, pickle, json
os.environ.setdefault('PRES_YEAR', '2026')
for _p in ('/home/user/projects/tqa-f', '/home/user/projects/tqa-f/research/h6-fibretr',
           '/home/user/projects/tqa-f/strategies/fibretr'):
    sys.path.insert(0, _p)
os.environ.setdefault('SLIP', '0.0001'); os.environ.setdefault('REINV', '1.0')
os.environ.setdefault('CAP', '20.0'); os.environ.setdefault('RISK_F', '0.003')
os.environ.setdefault('RISK_G', '0.0015'); os.environ.setdefault('PRIO', 'fibo')
OUT = os.environ.get('PDUMP_DIR', '/tmp/pd'); os.makedirs(OUT, exist_ok=True)

import psycopg2
c = psycopg2.connect(host=os.environ['FOREX_PG_HOST'], port=os.environ.get('FOREX_PG_PORT', '5432'),
                     dbname=os.environ['FOREX_PG_NAME'], user=os.environ['FOREX_PG_USER'])
cur = c.cursor(); cur.execute("SELECT yaml FROM shared.strategies WHERE name='fibretr' AND version='live'")
y = cur.fetchone()[0]; c.close(); y = y if isinstance(y, dict) else json.loads(y)
PAIRS = y['pairs'].split(','); os.environ['PRES_PAIRS'] = y['pairs']

import fibretr_mtm_amp as FB
CACHE = '/tmp/pd_base/bars.pkl'
if os.path.exists(CACHE):
    raw = pickle.load(open(CACHE, 'rb')); print('[cache] bars', flush=True)
else:
    raw = {p: FB.load_ticker_bars(p, '2026-01-01', '2026-12-31') for p in PAIRS}
    pickle.dump(raw, open(CACHE, 'wb'), protocol=4)

from run_fibretr_live import LiveEngine, load_cfg
cfg = load_cfg(pg={"host": os.environ['FOREX_PG_HOST'], "port": os.environ.get('FOREX_PG_PORT', '5432'),
                   "dbname": os.environ['FOREX_PG_NAME'], "user": os.environ['FOREX_PG_USER']})
cfg['START'] = FB.START; cfg['LEV'] = FB.LEV; cfg['MAXLEV'] = float(os.environ.get('MAXLEV', '0'))
for _k, _v in (('TRAILK', cfg.get('trail_k')), ('TRAILACT', cfg.get('trail_act')),
               ('DDPROT', cfg.get('dd_prot')), ('DDMAX', cfg.get('dd_max')),
               ('DDFLOOR', cfg.get('dd_floor')), ('DAILY_STOP', cfg.get('daily_stop_pct'))):
    if _v is not None:
        os.environ.setdefault(_k, str(_v))
eng = LiveEngine(cfg); eng.load_batch(raw)
lf = eng._fibo_trades(); lg = eng._grid_trades()
trades = lf + lg
print('[eng] fibo=%d grid=%d' % (len(lf), len(lg)), flush=True)

import numpy as np, pandas as pd
te_min = min(t[2] for t in trades); tx_max = max(t[3] for t in trades)
from datetime import datetime, timezone
def _day_start(ts, mode):
    dt = datetime.fromtimestamp(ts, tz=timezone.utc)
    return int((dt.replace(hour=0, minute=0, second=0) if mode == 'en'
                else dt.replace(hour=23, minute=59, second=59)).timestamp())
s0 = _day_start(te_min, 'en'); e0 = _day_start(tx_max, 'ex')
def _ts(b):
    return int((b['ts'] if b['ts'].tzinfo else b['ts'].replace(tzinfo=timezone.utc)).timestamp()) if hasattr(b['ts'], 'tzinfo') else int(b['ts'])
bars_win = {p: [b for b in raw[p] if s0 <= _ts(b) <= e0] for p in PAIRS}
all_ts = np.concatenate([np.array([_ts(b) for b in bars_win[p]], dtype='int64') for p in PAIRS])
grid = np.unique(all_ts); grid = grid[(grid >= te_min) & (grid <= tx_max)]
_df = pd.DataFrame([(t[0], t[1], int(t[2]), int(t[3]), float(t[4]), float(t[5]),
                     (None if t[6] is None else float(t[6])), bool(t[7])) for t in trades],
                   columns=['strat', 'pair', 'ts_entry', 'ts_exit', 'entry', 'stop', 'exit_pr', 'short']
                   ).sort_values('ts_entry')
etr = []
for _, r in _df.iterrows():
    etr.append((r['strat'], r['pair'], int(np.searchsorted(grid, r['ts_entry'])),
                int(np.searchsorted(grid, r['ts_exit'])), float(r['entry']), float(r['stop']), bool(r['short'])))
first = 'fibo' if os.environ['PRIO'] == 'fibo' else 'grid'
etr.sort(key=lambda x: (x[2], 0 if x[0] == first else 1))
print('[eng] tr=%d grid=%d' % (len(etr), len(grid)), flush=True)

import portfolio_backtest as PB
P = PB.prepare()
rtr = [(t[0], t[1], int(t[2]), int(t[3]), float(t[4]), float(t[5]), bool(t[7])) for t in P['tr']]
print('[ref] tr=%d grid=%d' % (len(rtr), len(P['grid'])), flush=True)
print('[ref] obi=%d' % sum(len(v) for v in P['obi'].values()), flush=True)

n = min(len(etr), len(rtr))
bad = [i for i in range(n) if etr[i] != rtr[i]]
print('ORDER DIFF at %d of %d' % (len(bad), n), flush=True)
for i in bad[:10]:
    print('  i=%d\n    E %s\n    R %s' % (i, etr[i], rtr[i]), flush=True)
print('len eq:', len(etr) == len(rtr), flush=True)
