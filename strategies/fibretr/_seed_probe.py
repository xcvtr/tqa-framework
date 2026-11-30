import os, sys
sys.path.insert(0, ".")
sys.path.insert(0, "..")
from strategies.fibretr.run_fibretr_live import LiveEngine, load_cfg
from strategies.trend_sma.data_provider import load_ticker_bars as load_bars

os.environ.setdefault("SLIP", "0.0001")
os.environ.setdefault("REINV", "1.0")
cfg = load_cfg(pg=None)
cfg["START"] = 2400.0
cfg["REINV"] = 1.0
cfg["CAP"] = 20.0
cfg["SLIP"] = 0.0001
cfg["LEV"] = 25.0
pairs = [p.strip() for p in cfg["pairs"].split(",") if p.strip()]
eng = LiveEngine(cfg, ex=None)  # dry

epoch = "2026-01-01"
eng.load_history(load_bars, pairs, epoch)
print(f"eq_full={eng.eq_full:.2f}  desired_poses={len(eng.desired)}")
print("eq:", f"{eng.eq:.2f}", " open_mtm:", eng.mtm, " spnl:", eng.spnl)

LEV = cfg["LEV"]
bal = 2400.0
total_margin = 0.0
for (strat, pair, short, nom, en) in eng.desired:
    lot = max(nom / 1000.0, 0.01)
    # FX контракт 100k на лот; маржа = lot*100000/LEV
    margin = lot * 100000.0 / LEV
    total_margin += margin
    print(f"  {strat:5s} {pair:8s} {'SHORT' if short else 'LONG'} nom={nom:.0f} lot={lot:.3f} margin={margin:.0f} (капитал-доля={margin/bal*100:.1f}%)")

print(f"\nСуммарная маржа желаемых: {total_margin:.0f} при балансе {bal} -> " +
      ("РАЗОРИТЕЛЬНО" if total_margin > bal else "укладывается"))
