
import os, sys
from datetime import datetime, timezone, timedelta
sys.path.insert(0, "/home/user/projects/tqa-f"); sys.path.insert(0, "/home/user/projects/tqa-f/strategies/fibretr")
os.environ.setdefault("FOREX_ROLL_DAYS", "30")
from strategies.fibretr.run_fibretr_live import LiveEngine, load_cfg
from strategies.trend_sma.data_provider import load_ticker_bars as load_bars
cfg = load_cfg(pg=dict(host="10.0.0.64", port=5432, dbname="forex", user="postgres"))
pairs = [p.strip() for p in str(cfg["pairs"]).split(",") if p.strip()]
eng = LiveEngine(cfg); eng.start_ts = int(sys.argv[1]); eng._exits = []
d0 = (datetime.now(timezone.utc) - timedelta(days=eng.roll_days)).strftime("%Y-%m-%d")
eng.load_history(load_bars, pairs, d0)
print("pnl_since_start=%+.2f n_exits=%d" % (eng.eq - eng.START, len(eng._exits)))
for e in eng._exits: print("EXIT", e)
print("desired n=", len(eng.desired))
for o in eng.desired: print("DESIRED", o)
