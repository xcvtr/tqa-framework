import sys, datetime as dt, hashlib
sys.path[:0] = ['.', 'research/h6-fibretr', 'strategies/fibretr']
from run_fibretr_live import LiveEngine, load_cfg
import fibretr_mtm_amp as FB

cfg = load_cfg(pg=None)
eng = LiveEngine(cfg)
raw = {}
for p in cfg['pairs'].split(','):
    try:
        raw[p] = FB.load_ticker_bars(p, '2026-11-01', '2026-12-08')
    except Exception as e:
        print(p, 'load fail', e)
eng.load_batch(raw)
tr = eng._fibo_trades() + eng._grid_trades()
SLIP = eng.SLIP

def eid(strat, pair, short, te, en):
    s = f"{strat}|{pair}|{'S' if short else 'L'}|{int(te)}|{float(en):.5f}"
    return hashlib.md5(s.encode()).hexdigest()[:12]

LIVE = ["792a644e2016", "fa4894cfe5be", "0f69075e91fd", "b2bdc6d0397a"]
D0 = int(dt.datetime(2026, 12, 6, 0, 0, tzinfo=dt.timezone.utc).timestamp())
D1 = int(dt.datetime(2026, 12, 8, 0, 0, tzinfo=dt.timezone.utc).timestamp())
idx = {}
for t in tr:
    strat, pair, te, tx, en, st, ex, short = t
    if not (D0 <= int(te) < D1):
        continue
    slipped = en * (1 - SLIP) if short else en * (1 + SLIP)
    idx[eid(strat, pair, short, te, slipped)] = (strat, pair, short, te, en, slipped)
    idx[eid(strat, pair, short, te, en)] = (strat, pair, short, te, en, en)  # без слипa

print("batch trades 06-07 Dec:", len(idx))
for k in LIVE:
    if k in idx:
        strat, pair, short, te, en, sl = idx[k]
        print(f"  MATCH {k} {strat} {pair} {'S' if short else 'L'} "
              f"{dt.datetime.fromtimestamp(int(te), dt.timezone.utc):%d %H:%M} en={en:.5f} slip={sl:.5f}")
    else:
        print(f"  MISS  {k} — входа нет в batch-прогоне")
print("\nвсе входы batch 07 Dec:")
for k, (strat, pair, short, te, en, sl) in sorted(idx.items(), key=lambda x: x[1][3]):
    if int(te) >= int(dt.datetime(2026, 12, 7, 0, 0, tzinfo=dt.timezone.utc).timestamp()):
        print("  %-4s %-7s %s %s en=%.5f" % (strat, pair, 'S' if short else 'L',
              dt.datetime.fromtimestamp(int(te), dt.timezone.utc).strftime('%H:%M'), en))
