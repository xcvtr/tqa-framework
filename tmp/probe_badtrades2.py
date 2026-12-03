import os, sys, datetime, collections
os.environ.setdefault("FOREX_PG_HOST", "10.0.0.64"); os.environ.setdefault("FOREX_PG_NAME", "forex")
sys.path.insert(0, "/home/user/projects/tqa-f")
from strategies.fibretr.run_fibretr_live import LiveEngine, load_cfg
from strategies.trend_sma.data_provider import load_ticker_bars
utc = datetime.timezone.utc
f = lambda x: datetime.datetime.fromtimestamp(x, utc).strftime("%m-%d %H:%M")
eng = LiveEngine(load_cfg(), ex=None); eng.start_ts = 1796217859
eng.load_history(load_ticker_bars, eng.pairs, "2026-01-01")
F = eng._fibo_trades()
bad = [t for t in F if t[3] <= t[2]]
print("bad:", len(bad), "of", len(F))
for t in bad[:8]:
    print("  ", t[1], "te", f(t[2]), "tx", f(t[3]), "en", t[4], "side", t[7])
print("distinct tx of bad:", collections.Counter(f(t[3]) for t in bad).most_common(5))
print("bad by pair:", collections.Counter(t[1] for t in bad).most_common())
