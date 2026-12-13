#!/usr/bin/env python3
"""ENG на каноне cp.024: печать первых входов/выходов с nom/pnl — почему eq уходит в минус."""
import os, sys, json, pickle
os.environ.setdefault('PRES_YEAR', '2026')
for _p in ('/home/user/projects/tqa-f', '/home/user/projects/tqa-f/research/h6-fibretr',
           '/home/user/projects/tqa-f/strategies/fibretr'):
    sys.path.insert(0, _p)
for _k, _v in (('SLIP', '0.0001'), ('REINV', '1.0'), ('CAP', '20.0'), ('RISK_F', '0.003'),
               ('RISK_G', '0.0015'), ('PRIO', 'fibo'), ('SPREAD', '1'), ('SWAP', '1'),
               ('MINSD', '3'), ('XHOLD', '1440'), ('FB_ENTRY', 'limit'), ('FB_TF', '15min')):
    os.environ.setdefault(_k, _v)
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
    print('[cache] frozen', flush=True)
from run_fibretr_live import LiveEngine, load_cfg
cfg = load_cfg(pg={"host": os.environ['FOREX_PG_HOST'], "port": os.environ.get('FOREX_PG_PORT', '5432'),
                   "dbname": os.environ['FOREX_PG_NAME'], "user": os.environ['FOREX_PG_USER']})
cfg['START'] = FB.START; cfg['LEV'] = FB.LEV; cfg['MAXLEV'] = float(os.environ.get('MAXLEV', '0'))
raw = {p: FB.load_ticker_bars(p, '2026-01-01', '2026-12-31') for p in y['pairs'].split(',')}
eng = LiveEngine(cfg); eng._opens = []; eng._exits = []; eng._exL = []; eng.load_batch(raw)
print('cfg SPREAD/SWAP/MINSD/XHOLD:', eng.SPREAD, eng.SWAP, eng.MINSD, eng.XHOLD, flush=True)
lf = eng._fibo_trades(); lg = eng._grid_trades()
eng._run_mtm(lf + lg)
print('ENG  :', eng.summary(), flush=True)
print('opens', len(eng._opens), 'exits', len(eng._exits), flush=True)
for r in eng._opens[:5]: print('OPEN', r, flush=True)
for r in eng._exits[:8]: print('EXIT', r, flush=True)
print('exL:', flush=True)
for r in eng._exL[:8]: print('EXL', r, flush=True)
# диагностика: фибо-сделки с en, не похожим на цену пары
_pxg = eng._pxg; _grid = eng._grid
for t in [x for x in lf if x[0] == 'fibo'][:5]:
    _i0 = int(np.searchsorted(_grid, t[2])); _i1 = min(_i0 + eng.XHOLD, len(_grid) - 1) if eng.XHOLD else int(np.searchsorted(_grid, t[3]))
    print('FIBO', t[1], 'en=%.5f' % t[4], 'i0=%d i1=%d' % (_i0, _i1),
          'pxg_at_i1=%.5f' % float(_pxg[t[1]][_i1]), 'span_minutes=%d' % (_grid[_i1] - _grid[_i0]), flush=True)
print('pxg eurjpy range:', float(np.nanmin(_pxg['eurjpy'])), float(np.nanmax(_pxg['eurjpy'])), flush=True)
