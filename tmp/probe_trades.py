import os, sys, datetime, collections
os.environ.setdefault("FOREX_PG_HOST", "10.0.0.64"); os.environ.setdefault("FOREX_PG_NAME", "forex")
os.environ.setdefault("FOREX_PG_PORT", "5432"); os.environ.setdefault("FOREX_PG_USER", "postgres")
sys.path.insert(0, "/home/user/projects/tqa-f")
from strategies.fibretr.run_fibretr_live import LiveEngine, load_cfg
from strategies.trend_sma.data_provider import load_ticker_bars

cfg = load_cfg()
eng = LiveEngine(cfg, ex=None)
pairs = eng.pairs
eng.load_history(load_ticker_bars, pairs, "2026-01-01")
print("bars_total:", sum(map(len, eng.bars.values())), "last eurusd:", eng.bars["eurusd"][-1]["ts"])
f = eng._fibo_trades(); g = eng._grid_trades()
print("fibo trades:", len(f), "grid trades:", len(g))
def latest(tr, n=8):
    tr = sorted(tr, key=lambda t: t[2])
    return tr[-n:]
print("fibo last:", [(str(datetime.datetime.utcfromtimestamp(t[2])), t[1], t[7]) for t in latest(f)])
print("grid last:", [(str(datetime.datetime.utcfromtimestamp(t[2])), t[1], t[7]) for t in latest(g)])
today0 = int(datetime.datetime(2026, 12, 2, tzinfo=datetime.timezone.utc).timestamp())
for name, tr in (("fibo", f), ("grid", g)):
    d = collections.Counter(str(datetime.datetime.utcfromtimestamp(t[2]).date()) for t in tr if t[2] >= today0)
    print(name, "today by hour:", dict(d))
    hh = collections.Counter(str(datetime.datetime.utcfromtimestamp(t[2]).strftime("%H")) for t in tr if t[2] >= today0)
    print(name, "hours:", dict(sorted(hh.items())))
