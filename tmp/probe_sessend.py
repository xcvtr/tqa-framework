import os, sys, datetime
os.environ.setdefault("FOREX_PG_HOST", "10.0.0.64"); os.environ.setdefault("FOREX_PG_NAME", "forex")
sys.path.insert(0, "/home/user/projects/tqa-f"); sys.path.insert(0, "/home/user/projects/tqa-f/research/h6-fibretr")
from strategies.trend_sma.data_provider import load_ticker_bars
import fibretr_mtm_amp as FB
from strategies.fibretr.detect import detect

bars = load_ticker_bars("gbpchf", "2026-11-15")
b15 = FB.resample(bars)
print("bars:", len(bars), "b15:", len(b15), "first b15 ts:", b15[0]["ts"], "last:", b15[-1]["ts"])
ev = detect(b15, {"X": FB.X, "entry": FB.ENTRY, "L": FB.L, "rat": FB.RAT, "atr_n": FB.ATR_N})
print("events:", len(ev))
for e in ev[-4:]:
    print("  imp_idx", e["idx_impulse"], "dir", e["direction"], "sess_end_ts", repr(e["sess_end_ts"]),
          "hh", round(e["hh"], 5), "ll", round(e["ll"], 5))
print("ts at imp_idx of last ev:", b15[ev[-1]["idx_impulse"]]["ts"])
print("make_events tail:")
for t in FB.make_events("gbpchf", b15)[-4:]:
    print("  ", datetime.datetime.fromtimestamp(t[1], datetime.timezone.utc), "->", datetime.datetime.fromtimestamp(t[2], datetime.timezone.utc), t[3], t[7])
