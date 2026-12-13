#!/usr/bin/env python3
"""Только REF.prepare(): отпечаток grid/tr (для сравнения с ENG). Пишет P в pickle."""
import os, sys, json, hashlib, pickle
os.environ.setdefault('PRES_YEAR', '2026')
for _p in ('/home/user/projects/tqa-f', '/home/user/projects/tqa-f/research/h6-fibretr',
           '/home/user/projects/tqa-f/strategies/fibretr'):
    sys.path.insert(0, _p)
os.environ.setdefault('SLIP', '0.0001'); os.environ.setdefault('REINV', '1.0')
os.environ.setdefault('CAP', '20.0'); os.environ.setdefault('RISK_F', '0.003')
os.environ.setdefault('RISK_G', '0.0015'); os.environ.setdefault('PRIO', 'fibo')
OUT = os.environ.get('PDUMP_DIR', '/tmp/pd')
import psycopg2
c = psycopg2.connect(host=os.environ['FOREX_PG_HOST'], port=os.environ.get('FOREX_PG_PORT', '5432'),
                     dbname=os.environ['FOREX_PG_NAME'], user=os.environ['FOREX_PG_USER'])
cur = c.cursor(); cur.execute("SELECT yaml FROM shared.strategies WHERE name='fibretr' AND version='live'")
y = cur.fetchone()[0]; c.close(); y = y if isinstance(y, dict) else json.loads(y)
os.environ['PRES_PAIRS'] = y['pairs']
for _k, _v in (('TRAILK', y.get('trail_k')), ('TRAILACT', y.get('trail_act')),
               ('DDPROT', y.get('dd_prot')), ('DDMAX', y.get('dd_max')),
               ('DDFLOOR', y.get('dd_floor')), ('DAILY_STOP', y.get('daily_stop_pct'))):
    if _v is not None:
        os.environ.setdefault(_k, str(_v))
import numpy as np
import fibretr_mtm_amp as FB
CACHE = '/tmp/pd_base/bars.pkl'
if os.path.exists(CACHE):
    _b = pickle.load(open(CACHE, 'rb')); FB.load_ticker_bars = lambda p, s=None, e=None: _b[p]
    print('[cache] bars frozen snapshot', flush=True)
import portfolio_backtest as PB
P = PB.prepare()
g = np.asarray(P['grid'], dtype='int64')
print('[ref] grid=%d md5=%s first=%d last=%d' % (len(g), hashlib.md5(g.tobytes()).hexdigest()[:12], g[0], g[-1]), flush=True)
print('[ref] tr=%d obi=%d' % (len(P['tr']), sum(len(v) for v in P['obi'].values())), flush=True)
PB.sim(P, float(y.get('risk_fibo', 0.04)), float(y.get('risk_grid', 0.0)))
pk = os.path.join(OUT, 'ref_P.pkl')
pickle.dump({'grid': g, 'tr': P['tr'], 'obi': P['obi']}, open(pk, 'wb'), protocol=4)
print('[ref] saved', pk, flush=True)
