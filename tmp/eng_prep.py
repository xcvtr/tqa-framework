#!/usr/bin/env python3
"""ENG._run_mtm на СВЕЖИХ барах: отпечаток grid + tr/obi -> pickle для дифа с ref_P.pkl."""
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
from run_fibretr_live import LiveEngine, load_cfg
cfg = load_cfg(pg={"host": os.environ['FOREX_PG_HOST'], "port": os.environ.get('FOREX_PG_PORT', '5432'),
                   "dbname": os.environ['FOREX_PG_NAME'], "user": os.environ['FOREX_PG_USER']})
cfg['START'] = FB.START; cfg['LEV'] = FB.LEV; cfg['MAXLEV'] = float(os.environ.get('MAXLEV', '0'))
PAIRS = y['pairs'].split(',')
raw = {p: FB.load_ticker_bars(p, '2026-01-01', '2026-12-31') for p in PAIRS}
print('[bars] %d' % sum(len(v) for v in raw.values()), flush=True)
eng = LiveEngine(cfg); eng._opens = []; eng.load_batch(raw)
lf = eng._fibo_trades(); lg = eng._grid_trades()
eng._run_mtm(lf + lg)
print('ENG  :', eng.summary(), flush=True)
g = np.asarray(eng._grid, dtype='int64')
print('[eng] grid=%d md5=%s first=%d last=%d' % (len(g), hashlib.md5(g.tobytes()).hexdigest()[:12], g[0], g[-1]), flush=True)
print('[eng] tr=%d obi=%d' % (len(eng._tr), sum(len(v) for v in eng._obi.values())), flush=True)
pickle.dump({'grid': g, 'tr': eng._tr, 'obi': eng._obi, 'opens': eng._opens},
            open(os.path.join(OUT, 'eng_P.pkl'), 'wb'), protocol=4)
print('[eng] saved', flush=True)
