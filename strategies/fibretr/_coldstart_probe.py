import os, sys, datetime
sys.path.insert(0, ".")
sys.path.insert(0, "..")
from strategies.fibretr.run_fibretr_live import LiveEngine, load_cfg
from strategies.trend_sma.data_provider import load_ticker_bars as load_bars

os.environ.setdefault("SLIP", "0.0001")
cfg = load_cfg(pg=None)
cfg["START"] = 2400.0; cfg["REINV"] = 1.0; cfg["CAP"] = 20.0
cfg["SLIP"] = 0.0001; cfg["LEV"] = 25.0
pairs = [p.strip() for p in cfg["pairs"].split(",") if p.strip()]

eng = LiveEngine(cfg, ex=None)
# cold start: исполняем только сделки с этого момента
eng.start_ts = int(datetime.datetime.now(datetime.timezone.utc).timestamp())
eng.load_history(load_bars, pairs, "2026-01-01")

print(f"COLD START: eq={eng.eq:.2f} eq_full={eng.eq_full:.2f} desired_poses={len(eng.desired)}")
print(f"  (eq должен = START=2400, НЕ 445k)")
bal = cfg["START"]
LEV = cfg["LEV"]
total_margin = 0.0
for (strat, pair, short, nom, en, *_) in eng.desired:
    lot = max(nom / 1000.0, 0.01)
    margin = lot * 100000.0 / LEV
    total_margin += margin
    print(f"  {strat:5s} {pair:8s} {'SHORT' if short else 'LONG'} nom={nom:.0f} lot={lot:.3f} margin={margin:.0f} ({margin/bal*100:.1f}% баланса)")
print(f"\nСуммарная маржа: {total_margin:.0f} при балансе {bal} -> " + ("В ЛЕЖИТ" if total_margin <= bal*2 else "ОПАСНО"))
print(f"MTM: {eng.mtm}  spnl: {(eng.spnl['fibo']+eng.spnl['grid']):.0f}")
