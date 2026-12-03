import os, sys, collections, datetime
os.environ.setdefault("FOREX_PG_HOST", "10.0.0.64"); os.environ.setdefault("FOREX_PG_NAME", "forex")
sys.path.insert(0, "/home/user/projects/tqa-f")
from strategies.trend_sma.data_provider import load_ticker_bars
from strategies.fibretr.detect import detect, check_fill

start = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=8)).strftime("%Y-%m-%d")
pairs = "eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audjpy,chfjpy,eurgbp,eurjpy,gbpchf,gbpjpy".split(",")
cfg = {"pairs": ",".join(pairs), "START": 2400.0, "REINV": 1.0, "CAP": 20.0, "SLIP": 0.0001,
       "LEV": 25.0, "risk_fibo": 0.003, "risk_grid": 0.0015, "PRIO": "fibo"}
ev_day = collections.Counter(); fill_day = collections.Counter(); last = []
for p in pairs:
    bars = load_ticker_bars(p, start=start)
    ev = detect(bars, cfg)
    for e in ev:
        ev_day[e["day"]] += 1
        for b in bars[e["idx_impulse"] + 1:]:
            if b["ts"] > e["sess_end_ts"]:
                break
            r = check_fill(e, b["hi"], b["lo"], b["ts"])
            if r != "none":
                fill_day[b["ts"].date().isoformat()] += 1
                last.append((str(b["ts"]), p, e["direction"], r))
                break
print("events/day:", dict(sorted(ev_day.items())))
print("FILLS/day:", dict(sorted(fill_day.items())))
print("total events", sum(ev_day.values()), "total fills", len(last))
print("last 12 fills:")
for x in sorted(last)[-12:]:
    print("  ", *x)
print("fills 13:00-14:10 UTC today:", sum(1 for x in last if x[0][:10] == "2026-12-02" and "13:" < x[0][11:16] or (x[0][:10] == "2026-12-02" and x[0][11:16] >= "13:00")))
