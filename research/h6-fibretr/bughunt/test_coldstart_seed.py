#!/usr/bin/env python3
"""Проверка C: при cold start (start_ts задан) eq = баланс брокера, без фантома реплея."""
import sys
sys.path.insert(0, '/home/user/projects/tqa-f')
sys.path.insert(0, '/home/user/projects/tqa-f/research/h6-fibretr')
sys.path.insert(0, '/home/user/projects/tqa-f/strategies/fibretr')
import fibretr_mtm_amp as FB
from run_fibretr_live import LiveEngine, load_cfg

cfg = load_cfg(pg=None)
cfg['pairs'] = 'eurusd,gbpusd,usdjpy,gbpjpy'
eng = LiveEngine(cfg)
eng.eq_broker = 2400.02
eng.eq_offset = 0.0

eng.start_ts = 1796392623                       # live
assert eng._eq_anchor(2400.00) == 2400.02, 'live-eq не привязан к балансу'
eng.start_ts = None                             # паритет-тест
eng.eq_offset = -12.5
assert abs(eng._eq_anchor(2412.5) - 2400.0) < 1e-9, 'паритет-режим сломан'
eng.start_ts = 1796392623; eng.eq_offset = 0.0

raw = {p: FB.load_ticker_bars(p, '2026-10-01', '2026-12-06') for p in cfg['pairs'].split(',')}
eng.load_batch(raw)
eng.recompute()
print('eq=%.2f eq_broker=%.2f mtm=%s n_open=%d' % (eng.eq, eng.eq_broker, eng.mtm, len(eng.desired)))
assert abs(eng.eq - 2400.02) < 1e-6, 'фантом реплея остался'
print('OK: realized eq = баланс брокера')
