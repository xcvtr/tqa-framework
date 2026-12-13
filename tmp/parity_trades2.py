#!/usr/bin/env python3
"""Паритет: где именно расходятся списки сделок. Кеширует prepare() в tmp/ref_prep.npz."""
import os, sys, math, pickle
os.environ.setdefault('PRES_YEAR', '2026')
sys.path.insert(0, '/home/user/projects/tqa-f')
sys.path.insert(0, '/home/user/projects/tqa-f/research/h6-fibretr')
sys.path.insert(0, '/home/user/projects/tqa-f/strategies/fibretr')
for k, v in (('SLIP', '0.0001'), ('REINV', '1.0'), ('CAP', '20.0'), ('PRIO', 'fibo')):
    os.environ.setdefault(k, v)
import numpy as np, pandas as pd
import fibretr_mtm_amp as FB
import portfolio_backtest as PB
from run_fibretr_live import LiveEngine, load_cfg

CACHE = '/home/user/projects/tqa-f/tmp/ref_prep.pkl'
if os.path.exists(CACHE):
    P = pickle.load(open(CACHE, 'rb'))
else:
    P = PB.prepare()
    pickle.dump(P, open(CACHE, 'wb'))
tr = P['tr']; grid = P['grid']
print('REF grid', len(grid), 'tr', len(tr))

Y = '2026'
cfg = load_cfg(pg=None); cfg['START'] = FB.START; cfg['LEV'] = FB.LEV; cfg['MAXLEV'] = 0.0
eng = LiveEngine(cfg); eng.MAXLEV = 0.0
raw = {}
for p in cfg['pairs'].split(','):
    try: raw[p] = FB.load_ticker_bars(p, f'{Y}-01-01', f'{Y}-12-31')
    except Exception: continue
eng.load_batch(raw)
tr_raw = eng._fibo_trades() + eng._grid_trades()

# сетка движка (код 1:1 из _run_mtm)
def _ts(b): return int(b['ts'].timestamp())
prs = [p for p in eng.pairs if p in eng.bars]
te_min = min(t[2] for t in tr_raw); tx_max = max(t[3] for t in tr_raw)
from datetime import datetime, timezone
def _day_start(ts, mode):
    dt = datetime.fromtimestamp(ts, tz=timezone.utc)
    return int((dt.replace(hour=0, minute=0, second=0) if mode == 'en'
                else dt.replace(hour=23, minute=59, second=59)).timestamp())
s0 = _day_start(te_min, 'en'); e0 = _day_start(tx_max, 'ex')
bw = {p: [b for b in eng.bars[p] if s0 <= _ts(b) <= e0] for p in prs}
g2 = np.unique(np.concatenate([np.array([_ts(b) for b in bw[p]], dtype='int64') for p in prs]))
g2 = g2[(g2 >= te_min) & (g2 <= tx_max)]
print('ENG grid', len(g2))
extra = np.setdiff1d(g2, grid); miss = np.setdiff1d(grid, g2)
print('в ENG лишние', len(extra), [str(pd.to_datetime(x, unit='s')) for x in extra[:6]])
print('в REF лишние', len(miss), [str(pd.to_datetime(x, unit='s')) for x in miss[:6]])

# tr движка (код 1:1 из _run_mtm:279-289)
_df = pd.DataFrame([(t[0], t[1], int(t[2]), int(t[3]), float(t[4]), float(t[5]),
                     (None if t[6] is None else float(t[6])), bool(t[7])) for t in tr_raw],
                   columns=['strat', 'pair', 'ts_entry', 'ts_exit', 'entry', 'stop', 'exit_pr', 'short']
                   ).sort_values('ts_entry')
trE = []
for _, r in _df.iterrows():
    trE.append((r['strat'], r['pair'], int(np.searchsorted(g2, r['ts_entry'])),
                int(np.searchsorted(g2, r['ts_exit'])), r['entry'], r['stop'], r['exit_pr'], r['short']))
trE.sort(key=lambda x: (x[2], 0 if x[0] == 'fibo' else 1))

def stats(name, T, G):
    z = [t for t in T if t[3] <= t[2]]
    e = [t for t in T if not (t[4] > 0)]
    print(f'{name}: tr={len(T)} i1<=i0={len(z)} en<=0={len(e)}')
    return z
zr = stats('REF', tr, grid); ze = stats('ENG', trE, g2)

# какие именно сделки REF дропает, а ENG нет
kr = {}
for t in tr: kr.setdefault((t[0], t[1], int(grid[t[2]])), []).append(t)
ke = {}
for t in trE: ke.setdefault((t[0], t[1], int(g2[t[2]])), []).append(t)
print('ключей REF', len(kr), 'ENG', len(ke), 'общих', len(set(kr) & set(ke)))
only_r = set(kr) - set(ke); only_e = set(ke) - set(kr)
print('только REF', len(only_r), 'только ENG', len(only_e))
for k in list(only_r)[:5]: print('  R', k, kr[k][:1])
for k in list(only_e)[:5]: print('  E', k, ke[k][:1])
# сравнение (i1-i0) по общим ключам
bad = [(k, kr[k][0][3] - kr[k][0][2], ke[k][0][3] - ke[k][0][2]) for k in (set(kr) & set(ke))
       if (kr[k][0][3] - kr[k][0][2]) != (ke[k][0][3] - ke[k][0][2])]
print('расхождение длительности', len(bad), bad[:5])
