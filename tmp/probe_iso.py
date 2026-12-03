import os, sys, datetime
os.environ.setdefault("FOREX_PG_HOST", "10.0.0.64"); os.environ.setdefault("FOREX_PG_NAME", "forex")
sys.path.insert(0, "/home/user/projects/tqa-f")
from strategies.fibretr.run_fibretr_live import LiveEngine, load_cfg
from strategies.trend_sma.data_provider import load_ticker_bars
import fibretr_mtm_amp as FB
utc = datetime.timezone.utc
f = lambda x: datetime.datetime.fromtimestamp(x, utc).strftime("%m-%d %H:%M")
eng = LiveEngine(load_cfg(), ex=None); eng.start_ts = 1796217859
eng.load_history(load_ticker_bars, eng.pairs, "2026-01-01")
bars = eng.bars["eurusd"]
ts = [b["ts"] for b in bars]
print("engine bars eurusd:", len(bars), "first", ts[0], "last", ts[-1], "sorted:", ts == sorted(ts), "dups:", len(ts) - len(set(ts)))
b15 = FB.resample(bars)
print("b15:", len(b15), "first", b15[0]["ts"], "sorted:", [b["ts"] for b in b15] == sorted(b["ts"] for b in b15))
bad = [t for t in FB.make_events("eurusd", b15) if t[2] <= t[1]]
print("bad:", len(bad), "of", len(FB.make_events("eurusd", b15)))
for t in bad[:5]:
    print("   te", f(t[1]), "tx", f(t[2]))
# то же на данных из чистого лоадера
bars2 = load_ticker_bars("eurusd", "2026-11-02")
print("loader bars:", len(bars2), "first", bars2[0]["ts"], "dups:", len(bars2) - len(set(b["ts"] for b in bars2)))
b15b = FB.resample(bars2)
bad2 = [t for t in FB.make_events("eurusd", b15b) if t[2] <= t[1]]
print("bad on loader data:", len(bad2), "of", len(FB.make_events("eurusd", b15b)))
