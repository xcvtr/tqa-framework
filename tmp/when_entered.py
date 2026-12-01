"""Когда модель считает вход vs когда реально шлём ENTER."""
import os, sys
sys.path.insert(0, "/home/user/projects/tqa-f")
sys.path.insert(0, "/home/user/projects/tqa-f/strategies/fibretr")
os.environ.setdefault("FOREX_ROLL_DAYS", "30")
os.environ.pop("FOREX_EXEC", None)
from datetime import datetime, timezone, timedelta
from strategies.fibretr.run_fibretr_live import LiveEngine, load_cfg, _eid, _ts_of
from strategies.trend_sma.data_provider import load_ticker_bars as load_bars

cfg = load_cfg(pg=dict(host="10.0.0.64", port="5432", dbname="forex", user="postgres", password=None))
pairs = [p.strip() for p in str(cfg.get("pairs", "")).split(",") if p.strip()]
eng = LiveEngine(cfg, ex=None)
eng.start_ts = 1796118164
eng.eq_offset = 0.0
d0 = (datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%d")
eng._fills = []
eng.load_history(load_bars, pairs, d0)
f = lambda t: datetime.fromtimestamp(int(t), timezone.utc).strftime("%H:%M")
print("SLIP=", eng.SLIP, "START=", eng.START)
print("\nвсе fills после start_ts (модельное время входа):")
for strat, pair, i, en in sorted(eng._fills, key=lambda x: x[2]):
    if strat == "grid": continue
print("  --- fibo fills в последние 6 часов ---")
now = datetime.now(timezone.utc).timestamp()
for strat, pair, i, en in eng._fills:
    bl = eng.bars.get(pair)
    if not bl or i >= len(bl): continue
    ts = _ts_of(bl[i])
    if now - ts > 6*3600: continue
    print(f"  {f(ts)} {strat:5}{pair:8}ен={en:.5f}")
print("\nтекущее desired (модельное время входа):")
for strat, pair, short, nom, en in eng.desired:
    print(f"  {strat:5}{pair:8}{'S' if short else 'L'} lot={nom/1e5:.3f} en={en:.5f} eid={_eid(strat,pair,short,en)}")
