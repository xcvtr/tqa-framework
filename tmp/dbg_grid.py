#!/usr/bin/env python3
import os, sys, pickle, traceback
os.environ.setdefault('PRES_YEAR', '2026')
for p in ('/home/user/projects/tqa-f', '/home/user/projects/tqa-f/research/h6-fibretr', '/home/user/projects/tqa-f/strategies/fibretr'):
    sys.path.insert(0, p)
import fibretr_mtm_amp as FB
from run_fibretr_live import LiveEngine, load_cfg
raw = pickle.load(open('/tmp/pd_base/bars.pkl', 'rb'))
cfg = load_cfg(pg=None); cfg['pairs'] = ','.join(raw.keys()); cfg['START'] = FB.START; cfg['LEV'] = FB.LEV
eng = LiveEngine(cfg); eng.load_batch(raw)
p = 'eurusd'
try:
    C = eng._grid_cache(p)
    print('cache:', type(C), 'None' if C is None else len(C.ts_int))
except Exception:
    traceback.print_exc()
import grid_mtm_amp as GM
print('CONF=', GM.CONF)
try:
    C = eng._grid_cache(p)
    gt = list(GM.grid_trades(C, *GM.CONF))
    print('grid_trades n=', len(gt)); print('sample', gt[:3])
except Exception:
    traceback.print_exc()
