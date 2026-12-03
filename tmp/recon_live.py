
"""Per-trade recon: model exits vs broker deals (live fibretr). Read-only."""
import os, sys
from datetime import datetime, timezone, timedelta
sys.path.insert(0, "/home/user/projects/tqa-f")
sys.path.insert(0, "/home/user/projects/tqa-f/strategies/fibretr")
os.environ.setdefault("FOREX_ROLL_DAYS", "30")
os.environ.pop("FOREX_EXEC", None)
import psycopg2
from strategies.fibretr.run_fibretr_live import LiveEngine, load_cfg, _eid
from strategies.trend_sma.data_provider import load_ticker_bars as load_bars

pg = dict(host="10.0.0.64", port=5432, dbname="forex", user="postgres", password=None)
cfg = load_cfg(pg=pg)
pairs = [p.strip() for p in str(cfg.get("pairs", "")).split(",") if p.strip()]
eng = LiveEngine(cfg, ex=None)
eng.start_ts = int(os.environ["FOREX_START_TS"])
eng.eq_offset = float(os.environ["FOREX_EQ_OFFSET"])
eng._exits = []
d0 = (datetime.now(timezone.utc) - timedelta(days=eng.roll_days)).strftime("%Y-%m-%d")
eng.load_history(load_bars, pairs, d0)
print("eq=%.2f pnl_realized=%.2f bars=%d" % (eng.eq, eng.eq - (eng.START + eng.eq_offset), sum(map(len, eng.bars.values()))))
s = {}
for strat, pair, eid, px, pnl, nom in eng._exits:
    s[eid] = (pair, px, pnl, nom)
    print("%-6s %-14s px=%s pnl=%+8.2f nom=%s" % (pair, eid, px, pnl, nom))
print("n_model_trades=%d sum_pnl=%+.2f" % (len(eng._exits), sum(x[4] for x in eng._exits)))
