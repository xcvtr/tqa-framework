import os, sys, datetime
os.environ.setdefault("FOREX_PG_HOST", "10.0.0.64"); os.environ.setdefault("FOREX_PG_NAME", "forex")
os.environ.setdefault("FOREX_PG_PORT", "5432"); os.environ.setdefault("FOREX_PG_USER", "postgres")
sys.path.insert(0, "/home/user/projects/tqa-f")
from strategies.fibretr.run_fibretr_live import LiveEngine, load_cfg
from strategies.trend_sma.data_provider import load_ticker_bars

cfg = load_cfg()
eng = LiveEngine(cfg, ex=None)
eng.start_ts = 1796217859          # как у живого процесса
eng.load_history(load_ticker_bars, eng.pairs, "2026-01-01")
print("cnt after load_history:", eng.cnt, "eq_model:", round(eng.eq_model, 2))
tr = eng._fibo_trades() + eng._grid_trades()
aft = [t for t in tr if t[2] >= eng.start_ts]
print("trades total:", len(tr), "after start_ts:", len(aft))
for t in sorted(aft, key=lambda x: x[2])[:10]:
    print("  ", datetime.datetime.fromtimestamp(t[2], datetime.timezone.utc), t[1], "short" if t[7] else "long",
          "en", t[4], "st", t[5], "ex_ts", datetime.datetime.fromtimestamp(t[3], datetime.timezone.utc))
print("gbpchf last bars:", [(str(b["ts"]), b["prc"]) for b in eng.bars["gbpchf"][-3:]])
