import os, sys, datetime
os.environ.setdefault("FOREX_PG_HOST", "10.0.0.64"); os.environ.setdefault("FOREX_PG_NAME", "forex")
sys.path.insert(0, "/home/user/projects/tqa-f"); sys.path.insert(0, "/home/user/projects/tqa-f/research/h6-fibretr")
from strategies.trend_sma.data_provider import load_ticker_bars
import fibretr_mtm_amp as FB
from strategies.fibretr.detect import detect, session_end, _to_dt

pairs = "eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audjpy,chfjpy,eurgbp,eurjpy,gbpchf,gbpjpy".split(",")
start = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=30)).strftime("%Y-%m-%d")
for p in pairs:
    bars = load_ticker_bars(p, start)
    if not bars:
        continue
    b15 = FB.resample(bars)
    ev = detect(b15, {"X": FB.X, "entry": FB.ENTRY, "L": FB.L, "rat": FB.RAT, "atr_n": FB.ATR_N})
    bad = [(e, b15[e["idx_impulse"]]["ts"]) for e in ev if e["sess_end_ts"] is not None and
           int(e["sess_end_ts"].replace(tzinfo=datetime.timezone.utc).timestamp()) <= int(b15[e["idx_impulse"]]["ts"].timestamp())]
    print(p, "bars", len(bars), "b15", len(b15), "first", b15[0]["ts"], "events", len(ev), "bad_sessend", len(bad))
    for e, ts in bad[:3]:
        print("   imp ts", ts, "tz", getattr(ts, "tzinfo", None), "| sess_end", e["sess_end_ts"], "| _to_dt", _to_dt(ts),
              "| session_end", session_end(ts))
