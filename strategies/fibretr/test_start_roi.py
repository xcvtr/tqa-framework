#!/usr/bin/env python3
"""Сравнение скорости набора ROI: START=1300 vs START=2400 (REINV=1, CAP=20).
ROI% при REINV=1 и %-риске должен быть масштаб-инвариантен; проверяем кап/мин-лот."""
import os, sys
os.environ.setdefault('PRES_YEAR', '2026')
sys.path.insert(0, '/home/user/projects/tqa-f')
sys.path.insert(0, '/home/user/projects/tqa-f/research/h6-fibretr')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('SLIP', '0.0001')
os.environ.setdefault('REINV', '1.0')
os.environ.setdefault('CAP', '20.0')
os.environ.setdefault('RISK_F', '0.003')
os.environ.setdefault('RISK_G', '0.0015')
os.environ.setdefault('PRIO', 'fibo')
import fibretr_mtm_amp as FB
import portfolio_backtest as PB
from run_fibretr_live import LiveEngine, load_cfg

cfg = load_cfg()
cfg['LEV'] = PB.LEV
PAIRS = cfg['pairs'].split(',')
os.environ['PRES_PAIRS'] = cfg['pairs']

for START in (1300, 2400, 50000):
    cfg['START'] = START
    cfg['start'] = START
    eng = LiveEngine(cfg)
    raw = {}
    for p in PAIRS:
        try: raw[p] = FB.load_ticker_bars(p, '2026-01-01', '2026-12-31')
        except Exception: continue
    eng.load_batch(raw)
    lf = eng._fibo_trades(); lg = eng._grid_trades()
    eng._run_mtm(lf + lg)
    print(f"START={START}: eq_full={eng.eq_full:.0f}  roi={100*(eng.eq_full/START-1):.1f}%  "
          f"fibo={eng.spnl['fibo']:.0f} grid={eng.spnl['grid']:.0f} "
          f"mtm={eng.mtm['fibo']+eng.mtm['grid']:.0f}",
          " ", eng.summary())
