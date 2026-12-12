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
# PRES_PAIRS ОБЯЗАН быть до импорта PB: TICKERS читается на импорте.
# Если задан FOREX_PG_HOST — берём РЕАЛЬНЫЙ прод-набор пар из PG (name=fibretr/version=live).
_pairs = 'eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,audjpy,chfjpy,eurjpy,gbpjpy,xauusd'
if os.environ.get('FOREX_PG_HOST'):
    import psycopg2
    _c = psycopg2.connect(host=os.environ['FOREX_PG_HOST'], port=os.environ.get('FOREX_PG_PORT', '5432'),
                          dbname=os.environ['FOREX_PG_NAME'], user=os.environ['FOREX_PG_USER'])
    _cur = _c.cursor()
    _cur.execute("SELECT yaml FROM shared.strategies WHERE name='fibretr' AND version='live'")
    _y = _cur.fetchone()[0]; _c.close()
    _y = _y if isinstance(_y, dict) else __import__('json').loads(_y)
    _pairs = _y.get('pairs', _pairs)
    print('[cfg] пары из PG:', _pairs)
os.environ.setdefault('PRES_PAIRS', _pairs)
# 🚨 канон cp.024 обязан прокидываться в ОБА движка ДО импорта (FB_ENTRY — константа модуля FB)
for _k, _v in (('SPREAD', '1'), ('SWAP', '1'), ('MINSD', '3'), ('XHOLD', '1440'),
               ('FB_ENTRY', 'limit'), ('FB_TF', '15min')):
    os.environ.setdefault(_k, _v)
import fibretr_mtm_amp as FB
# 🚨 один снимок баров для ENG и REF: вторая загрузка из живой PG видит НОВЫЕ бары (дрейф за
# минуты прогона) → grid/pxg расходятся → ложные 16 расхождений филов. Фиксируем снимок.
import pickle as _pk
_CACHE = os.environ.get('PARITY_BARS_PKL', '/tmp/pd_base/bars.pkl')
if os.path.exists(_CACHE):
    _b = _pk.load(open(_CACHE, 'rb'))
    FB.load_ticker_bars = lambda p, s=None, e=None: _b[p]
    print('[cache] frozen bars:', _CACHE)
from run_fibretr_live import LiveEngine, load_cfg

Y = os.environ.get('PRES_YEAR', '2026')
_pg = ({"host": os.environ['FOREX_PG_HOST'], "port": os.environ.get('FOREX_PG_PORT', '5432'),
        "dbname": os.environ['FOREX_PG_NAME'], "user": os.environ['FOREX_PG_USER']}
       if os.environ.get('FOREX_PG_HOST') else None)
cfg = load_cfg(pg=_pg)
cfg['START'] = FB.START; cfg['LEV'] = FB.LEV
cfg['MAXLEV'] = float(os.environ.get('MAXLEV', '0'))
# 🚨 env для REF выставляем ДО импорта PB: TRAILK/DDPROT/... читаются на импорте модуля.
# Без этого REF гоняет «голый» конфиг (trail=0, dd_prot=0) → паритет с live недостижим (cp.026).
for _k, _v in (('TRAILK', cfg.get('trail_k')), ('TRAILACT', cfg.get('trail_act')),
               ('DDPROT', cfg.get('dd_prot')), ('DDMAX', cfg.get('dd_max')),
               ('DDFLOOR', cfg.get('dd_floor')), ('DAILY_STOP', cfg.get('daily_stop_pct'))):
    if _v is not None:
        os.environ.setdefault(_k, str(_v))
import portfolio_backtest as PB
cfg['trail_k'] = float(os.environ['TRAILK']); cfg['trail_act'] = float(os.environ['TRAILACT'])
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

assert sorted(os.environ['PRES_PAIRS'].split(',')) == sorted(cfg['pairs'].split(',')), 'набор пар расходится'
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    PB.run(float(cfg['risk_fibo']), float(cfg['risk_grid']))
print('REF  :', buf.getvalue().strip().replace('\n', ' | '))
