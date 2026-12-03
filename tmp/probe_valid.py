import os, sys, datetime, collections
os.environ.setdefault("FOREX_PG_HOST", "10.0.0.64"); os.environ.setdefault("FOREX_PG_NAME", "forex")
sys.path.insert(0, "/home/user/projects/tqa-f")
from strategies.fibretr.run_fibretr_live import LiveEngine, load_cfg
from strategies.trend_sma.data_provider import load_ticker_bars
utc = datetime.timezone.utc
f = lambda x: datetime.datetime.fromtimestamp(x, utc)
eng = LiveEngine(load_cfg(), ex=None); eng.start_ts = 1796217859
eng.load_history(load_ticker_bars, eng.pairs, "2026-01-01")
F = eng._fibo_trades()
ok = [t for t in F if t[3] > t[2]]
bad = [t for t in F if t[3] <= t[2]]
print(f"fibo trades {len(F)}: в сессии {len(ok)}, ПОСЛЕ конца сессии {len(bad)} ({100*len(bad)/len(F):.0f}%)")
print("valid/day:", dict(sorted(collections.Counter(f(t[2]).date().isoformat() for t in ok).items())))
print("bad/day:", dict(sorted(collections.Counter(f(t[2]).date().isoformat() for t in bad).items())))
print("valid today:", [(f(t[2]).strftime('%H:%M'), t[1]) for t in sorted(ok, key=lambda x: x[2]) if f(t[2]).date() == datetime.date(2026, 12, 2)])
print("bad today:", [(f(t[2]).strftime('%H:%M'), t[1], "tx", f(t[3]).strftime('%m-%d %H:%M')) for t in sorted(bad, key=lambda x: x[2]) if f(t[2]).date() == datetime.date(2026, 12, 2)])
