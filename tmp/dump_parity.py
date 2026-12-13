#!/usr/bin/env python3
"""Дампы входов ENG (LiveEngine._run_mtm) vs REF (portfolio_backtest.run) + первое расхождение."""
import os, sys, io, contextlib
os.environ.setdefault('PRES_YEAR', '2026')
sys.path.insert(0, '/home/user/projects/tqa-f')
sys.path.insert(0, '/home/user/projects/tqa-f/research/h6-fibretr')
sys.path.insert(0, '/home/user/projects/tqa-f/strategies/fibretr')
os.environ.setdefault('SLIP', '0.0001')
os.environ.setdefault('REINV', '1.0')
os.environ.setdefault('CAP', '20.0')
os.environ.setdefault('RISK_F', '0.003')
os.environ.setdefault('RISK_G', '0.0015')
os.environ.setdefault('PRIO', 'fibo')

OUT = os.environ.get('PDUMP_DIR', '/tmp/pd')
os.makedirs(OUT, exist_ok=True)

_pairs = 'eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,audjpy,chfjpy,eurjpy,gbpjpy,xauusd'
if os.environ.get('FOREX_PG_HOST'):
    import psycopg2, json as _json
    _c = psycopg2.connect(host=os.environ['FOREX_PG_HOST'], port=os.environ.get('FOREX_PG_PORT', '5432'),
                          dbname=os.environ['FOREX_PG_NAME'], user=os.environ['FOREX_PG_USER'])
    _cur = _c.cursor()
    _cur.execute("SELECT yaml FROM shared.strategies WHERE name='fibretr' AND version='live'")
    _y = _cur.fetchone()[0]; _c.close()
    _y = _y if isinstance(_y, dict) else _json.loads(_y)
    _pairs = _y.get('pairs', _pairs)
    print('[cfg] пары из PG:', _pairs, flush=True)
os.environ.setdefault('PRES_PAIRS', _pairs)
import pickle
import fibretr_mtm_amp as FB
_CACHE='/tmp/pd_base/bars.pkl'
if os.path.exists(_CACHE):
    _bars=pickle.load(open(_CACHE,'rb')); FB.load_ticker_bars=lambda p,s=None,e=None:_bars[p]
    print('[cache] bars from pickle',flush=True)
from run_fibretr_live import LiveEngine, load_cfg

Y = os.environ.get('PRES_YEAR', '2026')
_pg = ({"host": os.environ['FOREX_PG_HOST'], "port": os.environ.get('FOREX_PG_PORT', '5432'),
        "dbname": os.environ['FOREX_PG_NAME'], "user": os.environ['FOREX_PG_USER']}
       if os.environ.get('FOREX_PG_HOST') else None)
cfg = load_cfg(pg=_pg)
cfg['START'] = FB.START; cfg['LEV'] = FB.LEV
cfg['MAXLEV'] = float(os.environ.get('MAXLEV', '0'))
for _k, _v in (('TRAILK', cfg.get('trail_k')), ('TRAILACT', cfg.get('trail_act')),
               ('DDPROT', cfg.get('dd_prot')), ('DDMAX', cfg.get('dd_max')),
               ('DDFLOOR', cfg.get('dd_floor')), ('DAILY_STOP', cfg.get('daily_stop_pct'))):
    if _v is not None:
        os.environ.setdefault(_k, str(_v))
os.environ['TDUMP'] = os.path.join(OUT, 'ref_trades.csv')
import portfolio_backtest as PB
cfg['trail_k'] = float(os.environ['TRAILK']); cfg['trail_act'] = float(os.environ['TRAILACT'])
PAIRS = cfg['pairs'].split(',')
print('[cfg] START=%s LEV=%s MAXLEV=%s RF=%s RG=%s trail=%s/%s dd=%s/%s/%s' % (
    cfg['START'], cfg['LEV'], cfg['MAXLEV'], cfg['risk_fibo'], cfg['risk_grid'],
    cfg['trail_k'], cfg['trail_act'], cfg['dd_prot'], cfg['dd_max'], cfg['dd_floor']), flush=True)

eng = LiveEngine(cfg)
eng._exits = []; eng._exL = []; eng._fills = []; eng._opens = []
raw = {}
for p in PAIRS:
    try:
        raw[p] = FB.load_ticker_bars(p, f'{Y}-01-01', f'{Y}-12-31')
    except Exception as e:
        print('[load] skip', p, e, flush=True); continue
eng.load_batch(raw)
print('[load] pairs=%d bars=%d' % (len(raw), sum(len(v) for v in raw.values())), flush=True)
lf = eng._fibo_trades(); lg = eng._grid_trades()
print('[trades] fibo=%d grid=%d' % (len(lf), len(lg)), flush=True)
eng._run_mtm(lf + lg)
print('ENG  :', eng.summary(), flush=True)
print('ENG  spnl fibo=%.0f grid=%.0f' % (eng.spnl['fibo'], eng.spnl['grid']), flush=True)

import pandas as pd
# obi-дамп ENG: порядок сделок внутри бара (определяет раздачу room)
_rows = []
for _i, _lst in eng._obi.items():
    for _t in _lst:
        _rows.append((_i, _t[0], _t[1], int(_t[3]), round(float(_t[4]), 8), int(_t[7])))
pd.DataFrame(_rows, columns=['i0', 'strat', 'pair', 'i1', 'entry', 'short']).to_csv(
    os.path.join(OUT, 'eng_obi.csv'), index=False)
pd.DataFrame(eng._opens, columns=['strat', 'pair', 'ts', 'en', 'st', 'short', 'nom', 'sd', 'emod', 'ddm']).to_csv(
    os.path.join(OUT, 'eng_opens.csv'), index=False)
pd.DataFrame(eng._exL, columns=['strat', 'pair', 'ts', 'pxo', 'why', 'en', 'st', 'sdpx']).to_csv(
    os.path.join(OUT, 'eng_exits.csv'), index=False)

buf = io.StringIO()
_orig_prep = PB.prepare


def _prep():
    P = _orig_prep()
    _r = []
    for _i, _lst in P['obi'].items():
        for _t in _lst:
            _r.append((_i, _t[0], _t[1], int(_t[3]), round(float(_t[4]), 8), int(_t[7])))
    pd.DataFrame(_r, columns=['i0', 'strat', 'pair', 'i1', 'entry', 'short']).to_csv(
        os.path.join(OUT, 'ref_obi.csv'), index=False)
    return P


PB.prepare = _prep
with contextlib.redirect_stdout(buf):
    PB.run(float(cfg['risk_fibo']), float(cfg['risk_grid']))
print('REF  :', buf.getvalue().strip().replace('\n', ' | '), flush=True)
