import os, sys, json
os.environ.setdefault('PRES_YEAR', '2026'); os.environ.setdefault('SLIP', '0.0001')
os.environ.setdefault('REINV', '1.0'); os.environ.setdefault('CAP', '20.0')
os.environ.setdefault('RISK_F', '0.003'); os.environ.setdefault('RISK_G', '0.0015')
os.environ.setdefault('PRIO', 'fibo')
sys.path[:0] = ['/home/user/projects/tqa-f', '/home/user/projects/tqa-f/research/h6-fibretr',
                '/home/user/projects/tqa-f/strategies/fibretr']
import fibretr_mtm_amp as FB
from run_fibretr_live import LiveEngine, load_cfg
cfg = load_cfg(pg=None); cfg['START'] = FB.START; cfg['LEV'] = FB.LEV
eng = LiveEngine(cfg); raw = {}
for p in cfg['pairs'].split(','):
    try: raw[p] = FB.load_ticker_bars(p, '2026-01-01', '2026-12-31')
    except Exception: continue
eng.load_batch(raw); eng._fibo_trades(); eng._grid_trades(); eng.recompute()
c = eng.cnt; print(f"filled={c['fill']} stops={c['stops']} exits={c['exits']} spnl={eng.spnl['fibo']:.0f}/{eng.spnl['grid']:.0f} eq_model={eng.eq_model:.2f}")
