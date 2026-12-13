#!/usr/bin/env python3
"""Только fibo-сделки: проверка en/st по парам (ищем мусорные уровни)."""
import os, sys, json, pickle
os.environ.setdefault('PRES_YEAR', '2026')
for _p in ('/home/user/projects/tqa-f', '/home/user/projects/tqa-f/research/h6-fibretr',
           '/home/user/projects/tqa-f/strategies/fibretr'):
    sys.path.insert(0, _p)
for _k, _v in (('SPREAD', '1'), ('SWAP', '1'), ('MINSD', '3'), ('XHOLD', '1440'),
               ('FB_ENTRY', 'limit'), ('FB_TF', '15min')):
    os.environ.setdefault(_k, _v)
import psycopg2
c = psycopg2.connect(host='10.0.0.64', port='5432', dbname='forex', user='postgres')
cur = c.cursor(); cur.execute("SELECT yaml FROM shared.strategies WHERE name='fibretr' AND version='live'")
y = cur.fetchone()[0]; c.close(); y = y if isinstance(y, dict) else json.loads(y)
os.environ['PRES_PAIRS'] = y['pairs']
import numpy as np
import fibretr_mtm_amp as FB
_b = pickle.load(open('/tmp/pd_base/bars.pkl', 'rb')); FB.load_ticker_bars = lambda p, s=None, e=None: _b[p]
from run_fibretr_live import LiveEngine, load_cfg
cfg = load_cfg(pg={"host": '10.0.0.64', "port": '5432', "dbname": 'forex', "user": 'postgres'})
eng = LiveEngine(cfg); eng.load_batch({p: _b[p] for p in y['pairs'].split(',')})
lf = eng._fibo_trades()
print('fibo trades', len(lf), flush=True)
import collections
bad = []
for t in lf:
    st_, pr, te, tx, en, stp, ex, sh = t
    if not (0.5 < en / float(np.median([b['prc'] for b in _b[pr][:200]])) < 2.0):
        bad.append(t)
print('suspect en vs median(first200):', len(bad), flush=True)
for t in bad[:8]:
    med = float(np.median([b['prc'] for b in _b[t[1]][:200]]))
    print('SUSPECT', t[1], 'en=%.5f' % t[4], 'st=%.5f' % t[5], 'median=%.5f' % med, flush=True)
ej = [t for t in lf if t[1] == 'eurjpy']
print('eurjpy n=', len(ej), flush=True)
for t in ej[:3]: print('EURJPY', 'en=%.5f st=%.5f' % (t[4], t[5]), 'te=%d tx=%d' % (t[2], t[3]), flush=True)
print('en range by pair:', {p: (round(min(t[4] for t in lf if t[1] == p), 4), round(max(t[4] for t in lf if t[1] == p), 4)) for p in sorted(set(t[1] for t in lf))}, flush=True)
print('st range by pair:', {p: (round(min(t[5] for t in lf if t[1] == p), 4), round(max(t[5] for t in lf if t[1] == p), 4)) for p in sorted(set(t[1] for t in lf))}, flush=True)
wide = [(t[1], round(t[4], 4), round(t[5], 4), round(abs(t[5] - t[4]) / t[4] * 100, 2)) for t in lf if abs(t[5] - t[4]) / t[4] > 0.03]
print('wide stops (>3%):', len(wide), wide[:10], flush=True)
