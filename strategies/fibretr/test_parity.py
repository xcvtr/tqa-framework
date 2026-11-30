#!/usr/bin/env python3
"""Паритет: сделки, генерируемые live-движком == research make_events/grid_trades (тот же источник)."""
import os, sys, importlib
os.environ.setdefault('PRES_YEAR', '2026')
sys.path.insert(0, '/home/user/projects/tqa-f')
sys.path.insert(0, '/home/user/projects/tqa-f/research/h6-fibretr')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from run_fibretr_live import LiveEngine, load_cfg
import fibretr_mtm_amp as FB
import grid_mtm_amp as GR
import sweep_fon_fibretr_v2 as SW

PAIRS = os.environ.get('PP', 'eurusd,gbpusd').split(',')
S, E = os.environ.get('PR', '2026-01-05,2026-01-16').split(',')
SEP0, SEP1 = int(__import__('datetime').datetime(*map(int, S.split('-')), tzinfo=__import__('datetime').timezone.utc).timestamp()), \
             int(__import__('datetime').datetime(*map(int, E.split('-')), tzinfo=__import__('datetime').timezone.utc).timestamp())

cfg = load_cfg(pg=None); cfg['pairs'] = ','.join(PAIRS)
eng = LiveEngine(cfg)
# грузим бары пакетом (одна пересборка; по-баровый режим только для реального live)
raw = {}
for p in PAIRS:
    raw[p] = FB.load_ticker_bars(p, S, E)
eng.load_batch(raw)
lf = eng._fibo_trades()
lg = eng._grid_trades()
eng._run_mtm(lf + lg)
print('LIVE [batch]', eng.summary())

# research фибо (тот же оконный источник)
rf = []
for p in PAIRS:
    b15 = FB.resample(FB.load_ticker_bars(p, S, E))
    rf += [r for r in FB.make_events(p, b15)]

def norm_f(rows, live):
    # live: (strat,pair,te,tx,en,st,ex,short); research: (pair,te,tx,en,st,hh,ll,side)
    if live:
        return sorted((r[1], int(r[2]), int(r[3]), round(r[4], 6), round(r[5], 6), r[7]) for r in rows)
    return sorted((r[0], int(r[1]), int(r[2]), round(r[3], 6), round(r[4], 6), r[7] == 's') for r in rows)
nl, nr = norm_f(lf, True), norm_f(rf, False)
s_l, s_r = set(nl), set(nr)
print(f'FIBO  live={len(nl)} ref={len(nr)} match={len(s_l & s_r)} live-only={len(s_l - s_r)} ref-only={len(s_r - s_l)}')
for x in sorted(s_l - s_r)[:5]: print('  live-only:', x)
for x in sorted(s_r - s_l)[:5]: print('  ref-only :', x)

# грид: research из того же Cache, фильтр по окну входа
importlib.reload(SW)
from sweep_fon_fibretr_v2 import Cache
rg = []
for p in PAIRS:
    rg += [r for r in GR.grid_trades(Cache(p), *GR.CONF)]




# research грид с ts: пересоберём как движок (Cache.ts_int[j0])
rg_with_ts = []
for p in PAIRS:
    C = Cache(p)
    for (pair, j0, ej, entry, stop, ex, side) in GR.grid_trades(C, *GR.CONF):
        rg_with_ts.append((p, int(C.ts_int[j0]), int(C.ts_int[ej]), float(entry), float(stop), float(ex), (side == 1)))
def norm_g2(rows, live):
    if live:  # ('grid', pair, te, tx, en, st, ex, short)
        return sorted((r[1], r[2], r[3], round(r[4], 6), round(r[5], 6), round(r[6], 6), r[7])
                      for r in rows if SEP0 <= r[2] <= SEP1)
    return sorted((r[0], r[1], r[2], round(r[3], 6), round(r[4], 6), round(r[5], 6), r[6])
                  for r in rows if SEP0 <= r[1] <= SEP1)
ngl, ngr = norm_g2(lg, True), norm_g2(rg_with_ts, False)
sg_l, sg_r = set(ngl), set(ngr)
print(f'GRID  live={len(ngl)} ref={len(ngr)} match={len(sg_l & sg_r)} live-only={len(sg_l - sg_r)} ref-only={len(sg_r - sg_l)}')
for x in sorted(sg_l - sg_r)[:5]: print('  live-only:', x[0], x[1], x[3:])
for x in sorted(sg_r - sg_l)[:5]: print('  ref-only :', x[0], x[1], x[3:])
