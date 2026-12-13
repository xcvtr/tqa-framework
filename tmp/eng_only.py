#!/usr/bin/env python3
"""Только движок: сколько сделок реально в obi и сколько филов. PARDBG=1."""
import os, sys
os.environ.setdefault('PRES_YEAR', '2026'); os.environ['PARDBG'] = '1'
sys.path.insert(0, '/home/user/projects/tqa-f')
sys.path.insert(0, '/home/user/projects/tqa-f/research/h6-fibretr')
sys.path.insert(0, '/home/user/projects/tqa-f/strategies/fibretr')
for k, v in (('SLIP', '0.0001'), ('REINV', '1.0'), ('CAP', '20.0'), ('PRIO', 'fibo'),
             ('RISK_F', '0.003'), ('RISK_G', '0.0015')):
    os.environ.setdefault(k, v)
import fibretr_mtm_amp as FB
from run_fibretr_live import LiveEngine, load_cfg
cfg = load_cfg(pg=None); cfg['START'] = FB.START; cfg['LEV'] = FB.LEV
eng = LiveEngine(cfg)
raw = {}
for p in cfg['pairs'].split(','):
    try: raw[p] = FB.load_ticker_bars(p, '2026-01-01', '2026-12-31')
    except Exception: continue
eng.load_batch(raw)
lf = eng._fibo_trades(); lg = eng._grid_trades()
print('trades', len(lf), '+', len(lg), '=', len(lf) + len(lg), flush=True)
eng._run_mtm(lf + lg)
print('ENG', eng.summary(), 'spnl', eng.spnl, flush=True)
print('dup trades:', len(lf + lg) - len({(t[0], t[1], t[2], t[3], round(t[4], 8), round(t[5], 8)) for t in lf + lg}))
