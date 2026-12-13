import os, sys, datetime as dt
sys.path.insert(0, "/home/user/projects/tqa-f")
os.environ.setdefault("PYTHONPATH", "/home/user/projects/tqa-f")
from strategies.fibretr.run_fibretr_live import LiveEngine, load_cfg
from strategies.trend_sma.data_provider import load_ticker_bars as load_bars

cfg = load_cfg()
pairs = [p.strip() for p in str(cfg.get("pairs", "")).split(",") if p.strip()]
eng = LiveEngine(cfg, ex=None)
eng.start_ts = int(open("/home/user/projects/tqa-f/strategies/fibretr/.live_state").read().strip())
eng.load_history(load_bars, pairs, None)
print("pairs", len(pairs), "bars", sum(map(len, eng.bars.values())), "start_ts",
      dt.datetime.fromtimestamp(eng.start_ts, dt.timezone.utc))
tr = eng._fibo_trades()
now = dt.datetime.now(dt.timezone.utc).timestamp()
print("fibo trades", len(tr))
recent = [t for t in tr if t[3] <= now and (now - t[3]) < 12 * 3600]
print("last12h entries", len(recent))
for t in sorted(tr, key=lambda x: x[3])[-8:]:
    print(" te", dt.datetime.fromtimestamp(t[3], dt.timezone.utc).strftime("%m-%d %H:%M"),
          "pair", t[0], "dir", "S" if t[2] else "L", "exit", t[4] if len(t) > 4 else "")
print("desired", len(eng.desired))
for d in eng.desired:
    print("  ", d)
