#!/usr/bin/env python3
"""Регресс: новый движок без филов брокера должен давать те же цифры, что HEAD."""
import sys, importlib.util
sys.path.insert(0, '/home/user/projects/tqa-f')
sys.path.insert(0, '/home/user/projects/tqa-f/research/h6-fibretr')
import fibretr_mtm_amp as FB

def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec); sys.modules[name] = m
    spec.loader.exec_module(m); return m

old = load('/home/user/projects/tqa-f/research/h6-fibretr/bughunt/_old_live.py', 'old_live')
new = load('/home/user/projects/tqa-f/strategies/fibretr/run_fibretr_live.py', 'new_live')

raw = {}
for p in ('eurusd', 'gbpjpy', 'usdjpy'):
    raw[p] = FB.load_ticker_bars(p, '2026-10-01', '2026-12-06')

out = {}
for tag, mod in (('old', old), ('new', new)):
    cfg = mod.load_cfg(pg=None); cfg['pairs'] = ','.join(raw)
    e = mod.LiveEngine(cfg)
    e.load_batch(raw)
    tr = e._fibo_trades() + e._grid_trades()
    e._run_mtm(tr)
    out[tag] = e.summary()
    print(tag.upper(), out[tag])
print('IDENTICAL' if out['old'] == out['new'] else 'DIFF!')
