import os, sys, datetime, collections
os.environ.setdefault("FOREX_PG_HOST", "10.0.0.64"); os.environ.setdefault("FOREX_PG_NAME", "forex")
sys.path.insert(0, "/home/user/projects/tqa-f")
from strategies.fibretr.run_fibretr_live import LiveEngine, load_cfg
from strategies.trend_sma.data_provider import load_ticker_bars

eng = LiveEngine(load_cfg(), ex=None)
eng.start_ts = 1796217859
eng.load_history(load_ticker_bars, eng.pairs, "2026-01-01")
F = eng._fibo_trades(); G = eng._grid_trades()
print("fibo:", len(F), "grid:", len(G), "sample fibo:", F[0])
print("sample grid:", G[0])
def ets(t):  # entry ts
    return t[1]
utc = datetime.timezone.utc
f_en = sorted(F, key=ets); g_en = sorted(G, key=ets)
print("fibo entries today by hour:", dict(sorted(collections.Counter(
    datetime.datetime.fromtimestamp(ets(t), utc).strftime("%H") for t in f_en
    if datetime.datetime.fromtimestamp(ets(t), utc).date() == datetime.date(2026, 12, 2)).items())))
print("grid entries today by hour:", dict(sorted(collections.Counter(
    datetime.datetime.fromtimestamp(ets(t), utc).strftime("%H") for t in g_en
    if datetime.datetime.fromtimestamp(ets(t), utc).date() == datetime.date(2026, 12, 2)).items())))
print("entries after 13:24 today:")
for t in f_en + g_en:
    ts = datetime.datetime.fromtimestamp(ets(t), utc)
    if ts >= datetime.datetime(2026, 12, 2, 13, 24, tzinfo=utc):
        print("  ", ts, t[0])
print("per-day entries (fibo+grid):", dict(sorted(collections.Counter(
    datetime.datetime.fromtimestamp(ets(t), utc).date().isoformat() for t in f_en + g_en).items())))
