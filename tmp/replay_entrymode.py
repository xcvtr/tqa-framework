import os, sys
sys.path.insert(0, '/home/user/projects/tqa-f')
import fibretr_mtm_amp as FB
from strategies.fibretr.run_fibretr_live import LiveEngine, load_cfg
from strategies.trend_sma.data_provider import load_ticker_bars as lb

pg = {"host": os.environ.get("FOREX_PG_HOST"), "dbname": os.environ.get("FOREX_PG_NAME"),
      "user": os.environ.get("FOREX_PG_USER")}
cfg = load_cfg(pg=pg or None)
pairs = [p.strip() for p in str(cfg.get("pairs", "")).split(",") if p.strip()]

for mode in ("limit", "both"):
    FB.ENTRY = mode
    eng = LiveEngine(cfg); eng.start_ts = None
    eng.load_history(lb, pairs, "2026-11-01")
    print(f"ENTRY={mode}: {eng.summary()} spnl_fibo={eng.spnl['fibo']:.2f}")
