import os, sys, datetime, collections
os.environ.setdefault("FOREX_PG_HOST", "10.0.0.64"); os.environ.setdefault("FOREX_PG_NAME", "forex")
sys.path.insert(0, "/home/user/projects/tqa-f")
from strategies.fibretr.run_fibretr_live import LiveEngine, load_cfg
from strategies.trend_sma.data_provider import load_ticker_bars

eng = LiveEngine(load_cfg(), ex=None)
eng.start_ts = 1796217859
eng.load_history(load_ticker_bars, eng.pairs, "2026-01-01")
tr = eng._fibo_trades()
bad = [t for t in tr if t[3] <= t[2]]
print("fibo trades:", len(tr), "with exit<=entry:", len(bad))
for t in bad[:10]:
    print("  ", t[0], "en", datetime.datetime.fromtimestamp(t[2], datetime.timezone.utc),
          "ex", datetime.datetime.fromtimestamp(t[3], datetime.timezone.utc))
print("last 6 fibo:", [(t[0], str(datetime.datetime.fromtimestamp(t[2], datetime.timezone.utc)),
                        str(datetime.datetime.fromtimestamp(t[3], datetime.timezone.utc))) for t in sorted(tr, key=lambda x: x[2])[-6:]])
print("bars span per pair:", {p: (str(b[0]['ts']), str(b[-1]['ts'])) for p, b in list(eng.bars.items())[:3]})
