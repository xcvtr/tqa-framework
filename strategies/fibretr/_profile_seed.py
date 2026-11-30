import time, os, sys, datetime
sys.path.insert(0, ".")
sys.path.insert(0, "..")
from strategies.fibretr.run_fibretr_live import LiveEngine, load_cfg
from strategies.trend_sma.data_provider import load_ticker_bars as load_bars

cfg = load_cfg(pg=None)
cfg["START"]=2400.0; cfg["REINV"]=1.0; cfg["CAP"]=20.0; cfg["SLIP"]=0.0001; cfg["LEV"]=25.0
pairs = [p.strip() for p in cfg["pairs"].split(",") if p.strip()]

eng = LiveEngine(cfg, ex=None)

t0=time.time()
print(f"загружаю бары {len(pairs)} пар от 2026-01-01 ...", flush=True)
for p in pairs:
    ts=time.time()
    bars = load_bars(p, "2026-01-01")
    n=len(bars) if bars else 0
    print(f"  {p}: {n} баров за {time.time()-ts:.1f}s", flush=True)
    if bars: eng.bars[p]=[dict(b) for b in bars]
print(f"загрузка баров: {time.time()-t0:.1f}s total", flush=True)

ti=time.time()
ft = eng._fibo_trades()
print(f"_fibo_trades: {len(ft)} сделок за {time.time()-ti:.1f}s", flush=True)

tg=time.time()
gt = eng._grid_trades()
print(f"_grid_trades: {len(gt)} сделок за {time.time()-tg:.1f}s", flush=True)

tm=time.time()
eng._run_mtm(ft+gt)
print(f"_run_mtm: {time.time()-tm:.1f}s  -> eq={eng.eq:.2f} desired={len(eng.desired)}", flush=True)

print(f"ВСЕГО: {time.time()-t0:.1f}s", flush=True)
