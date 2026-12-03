import os, sys, json, collections, datetime
os.environ.setdefault("FOREX_PG_HOST", "10.0.0.64"); os.environ.setdefault("FOREX_PG_NAME", "forex")
os.environ.setdefault("FOREX_PG_PORT", "5432"); os.environ.setdefault("FOREX_PG_USER", "postgres")
sys.path.insert(0, "/home/user/projects/tqa-f")
from strategies.trend_sma.data_provider import load_ticker_bars
from strategies.fibretr.detect import detect, check_fill

start = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=8)).strftime("%Y-%m-%d")
pairs = "eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audjpy,chfjpy,eurgbp,eurjpy,gbpchf,gbpjpy".split(",")
cfg = {"pairs": ",".join(pairs), "START": 2400.0, "REINV": 1.0, "CAP": 20.0, "SLIP": 0.0001,
       "LEV": 25.0, "risk_fibo": 0.003, "risk_grid": 0.0015, "PRIO": "fibo"}
ev_all = []
for p in pairs:
    bars = load_ticker_bars(p, start=start)
    ev = detect(bars, cfg)
    for e in ev:
        e["pair"] = p
    ev_all += ev
print("sample event:", {k: v for k, v in ev_all[0].items() if k in ("pair",) or not isinstance(v, (list, dict))})
# fills
by_day = collections.Counter(); filled_day = collections.Counter()
idx = collections.defaultdict(list)
for i, b in enumerate(bars):
    idx[b["ts"]].append(i)
pf = 0
for e in ev_all:
    d = str(e["ts"])[:10]
    by_day[d] += 1
print("events/day:", dict(sorted(by_day.items())))
print("total events:", len(ev_all))
