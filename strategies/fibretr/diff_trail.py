#!/usr/bin/env python3
"""По-сделочный diff: движок (run_fibretr_live) vs эталон portfolio_backtest.run().
CACHE=1 — переиспользовать дампы прошлого прогона (разбор без повторного 13-мин прогона)."""
import os, sys, io, contextlib, collections, datetime as dt, pickle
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
os.environ.setdefault('PRES_PAIRS', 'eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,audjpy,chfjpy,eurjpy,gbpjpy,xauusd')
TMP = os.environ.get('TDUMP') or '/home/user/.hermes/cache/scratch/tdump_diff.csv'
os.environ['TDUMP'] = TMP
import fibretr_mtm_amp as FB
from run_fibretr_live import LiveEngine, load_cfg
import portfolio_backtest as PB
import pandas as pd

Y = os.environ.get('PRES_YEAR', '2026')
CACHE = TMP + '.pkl'
cfg = load_cfg(pg=None)
cfg['START'] = FB.START; cfg['LEV'] = FB.LEV
cfg['MAXLEV'] = float(os.environ.get('MAXLEV', '0'))
cfg['trail_k'] = float(os.environ.get('TRAILK', '0'))
cfg['trail_act'] = float(os.environ.get('TRAILACT', '1.0'))

if os.environ.get('CACHE') and os.path.exists(CACHE):
    c = pickle.load(open(CACHE, 'rb'))
    exL, fills, grid, df = c['exL'], c['fills'], c['grid'], c['df']
else:
    eng = LiveEngine(cfg)
    eng._exits = []; eng._exL = []; eng._fills = []
    raw = {}
    for p in cfg['pairs'].split(','):
        try: raw[p] = FB.load_ticker_bars(p, f'{Y}-01-01', f'{Y}-12-31')
        except Exception: continue
    eng.load_batch(raw)
    eng._run_mtm(eng._fibo_trades() + eng._grid_trades())
    exL, fills, grid = eng._exL, eng._fills, eng._grid
    assert sorted(os.environ['PRES_PAIRS'].split(',')) == sorted(cfg['pairs'].split(',')), 'набор пар расходится'
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        PB.run(float(cfg['risk_fibo']), float(cfg['risk_grid']))
    for l in buf.getvalue().splitlines():
        if l.startswith('TRD '): print(l)
    print('REF :', buf.getvalue().strip().replace('\n', ' | ')[:400])
    df = pd.read_csv(TMP)
    pickle.dump({'exL': exL, 'fills': fills, 'grid': grid, 'df': df}, open(CACHE, 'wb'))

# en не сравниваем (движок — сырой вход, PB — со слиппеджем), st не сравниваем
# (PB пишет стоп до трейлинг-обновления бара выхода).
pk = lambda r: (r.strat, r.pair, str(r.why), round(float(r.pxo), 5))
ek = lambda e: (e[0], e[1], e[4], round(float(e[3]), 5))
cE = collections.Counter(ek(e) for e in exL)
cP = collections.Counter(pk(r) for r in df.itertuples() if r.why != 'open')
print('EXITS ENG=%d PB=%d | stops ENG=%d PB=%d' % (
    sum(cE.values()), sum(cP.values()),
    sum(1 for e in exL if e[4] == 'stop'), int((df.why == 'stop').sum())))

# 1) открытия по (strat,pair,ts): есть ли лишние/недостающие сделки
oE = collections.Counter((x[0], x[1], int(grid[int(x[2])])) for x in fills)
oP = collections.Counter((r.strat, r.pair, int(r.ts)) for r in df[df.why == 'open'].itertuples())
print('OPENS ENG=%d PB=%d' % (sum(oE.values()), sum(oP.values())))
aE, aP = oE - oP, oP - oE
print('opens only_ENG=%d only_PB=%d' % (sum(aE.values()), sum(aP.values())))
for k, v in list(aE.items())[:6]: print('  ENG+', k, v)
for k, v in list(aP.items())[:6]: print('  PB+ ', k, v)
print('по парам (fills):')
for p in sorted({x[1] for x in fills} | {r.pair for r in df[df.why == 'open'].itertuples()}):
    ne = sum(v for k, v in oE.items() if k[1] == p)
    npp = sum(v for k, v in oP.items() if k[1] == p)
    if ne != npp: print('   %-8s ENG=%d PB=%d' % (p, ne, npp))

# 2) первое расхождение по времени (выходы)
bE, bP = collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter)
for e in exL: bE[int(e[2])][ek(e)] += 1
for r in df.itertuples():
    if r.why != 'open': bP[int(r.ts)][pk(r)] += 1
f = next((t for t in sorted(set(bE) | set(bP)) if bE[t] != bP[t]), None)
print('FIRST ts=', f, dt.datetime.utcfromtimestamp(f) if f else '')
if f: print('  ENG:', dict(bE[f]), '\n  PB :', dict(bP[f]))
dE, dP = cE - cP, cP - cE
print('only_ENG=%d only_PB=%d' % (sum(dE.values()), sum(dP.values())))
for k, v in list(dE.items())[:6]: print('  ENG+', k, v)
for k, v in list(dP.items())[:6]: print('  PB+ ', k, v)
