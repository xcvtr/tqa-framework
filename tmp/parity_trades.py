#!/usr/bin/env python3
"""Диагностика паритета: сравниваем СПИСКИ сделок и сетку движка и эталона (порядок + состав)."""
import os, sys, math
os.environ.setdefault('PRES_YEAR', '2026')
sys.path.insert(0, '/home/user/projects/tqa-f')
sys.path.insert(0, '/home/user/projects/tqa-f/research/h6-fibretr')
sys.path.insert(0, '/home/user/projects/tqa-f/strategies/fibretr')
os.environ.setdefault('SLIP', '0.0001'); os.environ.setdefault('REINV', '1.0')
os.environ.setdefault('CAP', '20.0'); os.environ.setdefault('PRIO', 'fibo')
import fibretr_mtm_amp as FB
import portfolio_backtest as PB
from run_fibretr_live import LiveEngine, load_cfg

Y = os.environ.get('PRES_YEAR', '2026')
cfg = load_cfg(pg=None); cfg['START'] = FB.START; cfg['LEV'] = FB.LEV; cfg['MAXLEV'] = 0.0
PAIRS = cfg['pairs'].split(',')
print('pairs cfg:', PAIRS == PB.TICKERS, len(PAIRS), len(PB.TICKERS))

P = PB.prepare()                     # эталон: tr + grid
tr = P['tr']; grid = P['grid']
print('REF grid', len(grid), 'tr', len(tr))

eng = LiveEngine(cfg); eng.MAXLEV = 0.0
raw = {}
for p in PAIRS:
    try: raw[p] = FB.load_ticker_bars(p, f'{Y}-01-01', f'{Y}-12-31')
    except Exception: continue
eng.load_batch(raw)
tr_raw = eng._fibo_trades() + eng._grid_trades()
print('ENG raw trades', len(tr_raw))

# 1) сетка: должна быть та же длина
import numpy as np
eng._run_mtm(tr_raw)   # чтобы построить grid/pxg внутри (они локальны) — пересоберём отдельно
# пересоберём сетку движка тем же кодом, что в _run_mtm
prs = [p for p in eng.pairs if p in eng.bars]
te_min = min(t[2] for t in tr_raw); tx_max = max(t[3] for t in tr_raw)
from datetime import datetime, timezone
def _ts(b): return int(b['ts'].timestamp())
def _day_start(ts, mode):
    dt = datetime.fromtimestamp(ts, tz=timezone.utc)
    return int((dt.replace(hour=0,minute=0,second=0) if mode=='en' else dt.replace(hour=23,minute=59,second=59)).timestamp())
s0=_day_start(te_min,'en'); e0=_day_start(tx_max,'ex')
bw={p:[b for b in eng.bars[p] if s0<=_ts(b)<=e0] for p in prs}
g2=np.unique(np.concatenate([np.array([_ts(b) for b in bw[p]],dtype='int64') for p in prs]))
g2=g2[(g2>=te_min)&(g2<=tx_max)]
print('ENG grid', len(g2), 'same as REF:', len(g2)==len(grid) and bool((g2==grid).all()))

# 2) состав сделок как мультимножество (без порядка)
def key(t):
    strat,pair,i0,i1,en,st,ex,short = t
    return (strat,pair,i1,round(float(en),6),round(float(st),6),
            None if ex is None or (isinstance(ex,float) and math.isnan(ex)) else round(float(ex),6), bool(short))
from collections import Counter
cr = Counter(key(t) for t in tr)
ce = Counter(key(t) for t in tr_raw)
print('REF uniq', len(cr), 'ENG uniq', len(ce), 'общих', len(cr & ce))
d1 = cr - ce; d2 = ce - cr
print('только в REF', sum(d1.values()), 'только в ENG', sum(d2.values()))
for k, v in list(d1.items())[:5]: print('  REF-only', v, k)
for k, v in list(d2.items())[:5]: print('  ENG-only', v, k)

# 3) по парам
for grp in ('fibo','grid'):
    ar = sorted([t for t in tr if t[0]==grp], key=lambda x:(x[2],x[1]))
    ae = sorted([t for t in tr_raw if t[0]==grp], key=lambda x:(x[2],x[1]))
    print(grp, 'REF', len(ar), 'ENG', len(ae), 'same-seq:', [key(x) for x in ar]==[key(x) for x in ae])
