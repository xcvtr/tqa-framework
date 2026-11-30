#!/usr/bin/env python3
"""ФИНАЛЬНЫЙ паритет: live-движок (batch, полный год, все 13 пар) vs research portfolio_backtest.run().
Сравниваем портфельные счётчики и итоговую equity (bit-в-bit)."""
import os, sys, io, contextlib, importlib
os.environ.setdefault('PRES_YEAR', '2026')
sys.path.insert(0, '/home/user/projects/tqa-f')
sys.path.insert(0, '/home/user/projects/tqa-f/research/h6-fibretr')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
# env ДО импорта portfolio_backtest: он читает SLIP/REINV/CAP на уровне модуля (строки 39-42)
cfg0 = None  # будет заполнен ниже; параметры паритета выставляем сразу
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
cfg['START'] = FB.START; cfg['LEV'] = FB.LEV  # паритет-параметры: тождественные research
PAIRS = cfg['pairs'].split(',')

# --- LIVE движок (batch, одна пересборка всех сделок на всю историю) ---
eng = LiveEngine(cfg)
raw = {}
for p in PAIRS:
    try:
        raw[p] = FB.load_ticker_bars(p, f'{Y}-01-01', f'{Y}-12-31')
    except Exception:
        continue
eng.load_batch(raw)
lf = eng._fibo_trades(); lg = eng._grid_trades()
eng._run_mtm(lf + lg)
live = eng.summary()
print('LIVE  :', live, '| trades fibo=%d grid=%d' % (len(lf), len(lg)))

# --- ETALON (env уже выставлен до импорта; run(RF,RG) читает остальное из модульных const) ---
os.environ['PRES_PAIRS'] = cfg['pairs']
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    PB.run(float(cfg['risk_fibo']), float(cfg['risk_grid']))
print('REF   :', buf.getvalue().strip().replace('\n', ' | '))
