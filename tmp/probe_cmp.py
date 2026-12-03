import os, sys, datetime
os.environ.setdefault("FOREX_PG_HOST", "10.0.0.64"); os.environ.setdefault("FOREX_PG_NAME", "forex")
sys.path.insert(0, "/home/user/projects/tqa-f"); sys.path.insert(0, "/home/user/projects/tqa-f/research/h6-fibretr")
from strategies.trend_sma.data_provider import load_ticker_bars
import fibretr_mtm_amp as FB
from strategies.fibretr.detect import detect
utc = datetime.timezone.utc
f = lambda x: datetime.datetime.fromtimestamp(x, utc).strftime("%m-%d %H:%M")
bars = load_ticker_bars("eurusd", "2026-11-02")
b15 = FB.resample(bars)
ev = detect(b15, {"X": FB.X, "entry": FB.ENTRY, "L": FB.L, "rat": FB.RAT, "atr_n": FB.ATR_N})
me = FB.make_events("eurusd", b15)
print("events:", len(ev), "make_events:", len(me))
print("X", FB.X, "ENTRY", FB.ENTRY, "L", FB.L, "RAT", FB.RAT, "ATR_N", FB.ATR_N)
for e in ev[:6]:
    t = e["idx_impulse"]
    print("  imp", t, "bar", b15[t]["ts"], "sess_end", e["sess_end_ts"],
          "end_ep", int(e["sess_end_ts"].replace(tzinfo=utc).timestamp()) if e["sess_end_ts"] else None,
          "ts_imp_ep", int(b15[t]["ts"].timestamp()))
for t in me[:6]:
    print("  ME te", f(t[1]), "tx", f(t[2]), "raw", t[1], t[2])
