#!/usr/bin/env python3
"""Сверка закрытого PnL покомпонентно: движок (eng.spnl) vs настоящий PB.run().
Добавляем к движку трекинг spnl (уже есть) и выводим рядом с эталоном."""
import os, sys, io, contextlib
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
from run_fibretr_live import LiveEngine, load_cfg
import portfolio_backtest as PB

Y = os.environ.get('PRES_YEAR', '2026')
cfg = load_cfg(pg=None)
cfg['START'] = FB.START; cfg['LEV'] = FB.LEV
cfg['MAXLEV'] = float(os.environ.get('MAXLEV', '0'))  # env, иначе DEFAULT_CFG (не тянуть прод-значение)
PAIRS = cfg['pairs'].split(',')

eng = LiveEngine(cfg)
raw = {}
for p in PAIRS:
    try: raw[p] = FB.load_ticker_bars(p, f'{Y}-01-01', f'{Y}-12-31')
    except Exception: continue
eng.load_batch(raw)
lf = eng._fibo_trades(); lg = eng._grid_trades()
eng._run_mtm(lf + lg)
print('ENG  :', eng.summary())
print('ENG  spnl fibo=%.0f grid=%.0f   => закрытых всего=%.0f  +START=%d' % (
    eng.spnl['fibo'], eng.spnl['grid'], eng.spnl['fibo']+eng.spnl['grid'], eng.START))

os.environ['PRES_PAIRS'] = cfg['pairs']
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    PB.run(float(cfg['risk_fibo']), float(cfg['risk_grid']))
print('REF  :', buf.getvalue().strip().replace('\n', ' | '))
