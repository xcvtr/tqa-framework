import sys, datetime as dt, hashlib
sys.path[:0] = ['.', 'research/h6-fibretr', 'strategies/fibretr']
import fibretr_mtm_amp as FB

PAIRS = "eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audjpy,chfjpy,eurgbp,eurjpy,gbpchf,gbpjpy".split(',')
LIVE = {  # eid -> (pair, side, model_entry) из live.log
    "792a644e2016": ("eurusd", "L", 1.08500),
    "fa4894cfe5be": ("usdchf", "S", 0.85111),
    "0f69075e91fd": ("usdcad", "S", None),
    "b2bdc6d0397a": ("gbpusd", "L", 1.30200),
}

def eid(pair, short, te, en):
    s = f"fibo|{pair}|{'S' if short else 'L'}|{int(te)}|{float(en):.5f}"
    return hashlib.md5(s.encode()).hexdigest()[:12]

D0 = int(dt.datetime(2026, 12, 6, 0, 0, tzinfo=dt.timezone.utc).timestamp())
D1 = int(dt.datetime(2026, 12, 8, 0, 0, tzinfo=dt.timezone.utc).timestamp())
bt = {}
for p in PAIRS:
    try:
        bars = FB.load_ticker_bars(p, '2026-11-01', '2026-12-08')
    except Exception as e:
        print(f"{p}: load fail {e}"); continue
    for e in FB.make_events(p, FB.resample(bars)):
        te, en, side = int(e[1]), float(e[3]), e[7]
        if D0 <= te < D1:
            bt[eid(p, side == 's', te, en)] = (p, side, te, en)

print("bt events 06-07 Dec:", len(bt))
hit = 0
for k, (p, s, en) in LIVE.items():
    if k in bt:
        bp, bs, bte, ben = bt[k]
        print(f"  MATCH {k} {p} {s} te={dt.datetime.fromtimestamp(bte, dt.timezone.utc):%d %H:%M} en={ben:.5f}")
        hit += 1
    else:
        print(f"  MISS  {k} {p} {s} model_en={en} — такого входа в bt нет")
print(f"\n1-в-1: {hit}/{len(LIVE)}")
print("\nbt входы 07 Dec по этим парам:")
for k, (p, s, te, en) in sorted(bt.items(), key=lambda x: x[1][2]):
    if p in ('eurusd', 'usdchf', 'usdcad', 'gbpusd') and te >= int(dt.datetime(2026, 12, 7, 0, 0, tzinfo=dt.timezone.utc).timestamp()):
        print("  %-7s %s %s en=%.5f eid=%s" % (p, s, dt.datetime.fromtimestamp(te, dt.timezone.utc).strftime('%H:%M'), en, k))
