#!/usr/bin/env python3
"""REF (portfolio_backtest) без грид-сделок -> сравнение с ENG. Доказывает, что вся разница от грид-строк в df."""
import os, sys, pickle, io, contextlib
os.environ.setdefault('PRES_YEAR', '2026')
sys.path.insert(0, '/home/user/projects/tqa-f')
sys.path.insert(0, '/home/user/projects/tqa-f/research/h6-fibretr')
sys.path.insert(0, '/home/user/projects/tqa-f/strategies/fibretr')
for k, v in (('SLIP', '0.0001'), ('REINV', '1.0'), ('CAP', '20.0'), ('PRIO', 'fibo'),
             ('RISK_F', '0.003'), ('RISK_G', '0.0015'), ('MAXLEV', '15')):
    os.environ.setdefault(k, v)
import psycopg2, json
c = psycopg2.connect(host='10.0.0.64', port='5432', dbname='forex', user='postgres'); cur = c.cursor()
cur.execute("SELECT yaml FROM shared.strategies WHERE name='fibretr' AND version='live'")
y = cur.fetchone()[0]; c.close(); y = y if isinstance(y, dict) else json.loads(y)
os.environ['PRES_PAIRS'] = y['pairs']
os.environ.setdefault('TRAILK', str(y['trail_k'])); os.environ.setdefault('TRAILACT', str(y['trail_act']))
os.environ.setdefault('DDPROT', str(y['dd_prot'])); os.environ.setdefault('DDMAX', str(y['dd_max']))
os.environ.setdefault('DDFLOOR', str(y['dd_floor']))
import fibretr_mtm_amp as FB
_c = pickle.load(open('/tmp/pd_base/bars.pkl', 'rb'))
FB.load_ticker_bars = lambda p, s=None, e=None: _c[p]      # кэш вместо CH
import portfolio_backtest as PB
PB.grid_trades_unified = lambda: []                        # <<< без грида
if os.environ.get('TDUMP_OUT'):
    os.environ['TDUMP'] = os.environ['TDUMP_OUT']
print('[run] REF без грида', flush=True)
PB.run(float(y['risk_fibo']), 0.0)
