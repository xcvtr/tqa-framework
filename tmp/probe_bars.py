import os, sys, datetime, time
os.environ.setdefault("FOREX_PG_HOST", "10.0.0.64"); os.environ.setdefault("FOREX_PG_NAME", "forex")
os.environ.setdefault("FOREX_PG_PORT", "5432"); os.environ.setdefault("FOREX_PG_USER", "postgres")
sys.path.insert(0, "/home/user/projects/tqa-f")
from strategies.trend_sma.data_provider import load_ticker_bars
b = load_ticker_bars("eurusd", start="2026-12-01")
print("type", type(b), "n", len(b))
last = b[-1] if isinstance(b, list) else b.iloc[-1]
print("last", last)
if hasattr(b, "index"):
    print("index[-1]", b.index[-1])
print("now utc", datetime.datetime.utcnow())
