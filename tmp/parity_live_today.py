import os, sys, datetime as dt
sys.path[:0] = ['.', 'research/h6-fibretr', 'strategies/fibretr']
import fibretr_mtm_amp as FB

PAIRS = "eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audjpy,chfjpy,eurgbp,eurjpy,gbpchf,gbpjpy".split(',')
DAY0 = int(dt.datetime(2026, 12, 7, 0, 0, tzinfo=dt.timezone.utc).timestamp())
DAY1 = int(dt.datetime(2026, 12, 8, 0, 0, tzinfo=dt.timezone.utc).timestamp())

live = [
    ("eurusd", "L", "08:34", 1.08464),
    ("usdchf", "S", "08:34", 0.85146),
    ("usdcad", "S", "08:47", 1.42014),
    ("eurusd", "L", "08:48", 1.08464),
    ("gbpusd", "L", "08:50", 1.30152),
    ("usdchf", "S", "10:36", 0.85146),
]
LIVE_TS = {}
for p, s, hhmm, px in live:
    h, m = map(int, hhmm.split(':'))
    LIVE_TS[(p, s, hhmm)] = int(dt.datetime(2026, 12, 7, h, m, tzinfo=dt.timezone.utc).timestamp())

print("BT события за 2026-12-07 (fibo):")
bt = []
for p in PAIRS:
    try:
        bars = FB.load_ticker_bars(p, '2026-11-01', '2026-12-08')
    except Exception as ex:
        print(f"  {p}: load fail {ex}"); continue
    for e in FB.make_events(p, FB.resample(bars)):
        te, en, side = int(e[1]), float(e[3]), e[7]
        if DAY0 <= te < DAY1:
            bt.append((p, side, te, en))
            print("  %-7s %s %s  entry=%.5f" % (p, side, dt.datetime.fromtimestamp(te, dt.timezone.utc).strftime('%H:%M'), en))

print("\nСверка live → bt (допуск ±15 мин, цена ±2 пп):")
for p, s, hhmm, px in live:
    t_live = LIVE_TS[(p, s, hhmm)]
    best = None
    for (bp, bs, bte, ben) in bt:
        if bp != p: continue
        if (bs == 'l') != (s == 'L'): continue
        if abs(bte - t_live) > 900: continue
        best = (bte, ben)
    if best:
        dmin = (best[0] - t_live) / 60
        dpip = (best[1] - px) * (100 if p.endswith('jpy') else 10000)
        print("  MATCH %-7s %s %s  live_px=%.5f bt_en=%.5f  dT=%+.0fмин dPx=%+.1fпп" % (p, s, hhmm, px, best[1], dmin, dpip))
    else:
        print("  NO-BT %-7s %s %s  live_px=%.5f — в бэктесте входа в этом окне НЕТ" % (p, s, hhmm, px))
