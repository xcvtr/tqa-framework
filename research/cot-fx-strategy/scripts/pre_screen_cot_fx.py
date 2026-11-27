#!/usr/bin/env python3
"""COT FX pre-screen gate: |corr(COT net ↔ forward 1-wk return)| ≤ 0.03 → STOP.

Runs ≤2 min without model. Uses COT JSON + ClickHouse FX bars (2019+ overlap).
Per SPEC §36: |corr| ≤ 0.03 → СТОП, full backtest not run.
§37: sign stability of z across ≥2 independent epochs (years).
Mappings: COT sym → ClickHouse bars symbol (lowercase).
"""
import json, glob, os, numpy as np, pandas as pd
from datetime import datetime, timedelta
import clickhouse_connect

COT_DIR = "/home/user/tmp/cot_raw"
# COT symbols → ClickHouse bars table symbols (exact lowercase names)
CH_SYMBOL_MAP = {
    "EUR": "eurusd", "GBP": "gbpusd", "JPY": "usdjpy",
    "CHF": "usdchf", "CAD": "usdcad", "AUD": "audusd",
    "NZD": "nzdusd",
}

# Load COT data
cot = {}
for f in sorted(glob.glob(os.path.join(COT_DIR, "*_cot.json"))):
    sym = os.path.basename(f).split("_")[0]
    cot[sym] = json.load(open(f))

ch = clickhouse_connect.get_client(host="10.0.0.60", port=8123, database="forex")

all_nets = []
all_fwd = []

for cot_sym, fx_sym in CH_SYMBOL_MAP.items():
    if cot_sym not in cot:
        print(f"SKIP {cot_sym}: not in COT data")
        continue

    # Get FX daily close for this pair
    rows = ch.query(
        f"SELECT time, close FROM forex.bars WHERE symbol='{fx_sym}' ORDER BY time"
    ).result_rows
    if not rows:
        print(f"WARN: no CH data for {fx_sym}")
        continue
    df = pd.DataFrame(rows, columns=["time", "close"])
    df["time"] = pd.to_datetime(df["time"])
    # Filter 2019+ (overlap with FX data; COT spans 2010-2026)
    df = df[df["time"] >= "2019-01-01"].copy()
    if df.empty:
        print(f"WARN: no 2019+ data for {fx_sym}")
        continue
    # Ensure tz-naive for comparison with cot_date
    df["time"] = df["time"].dt.tz_localize(None)

    # Build weekly COT net series: keep one net per ISO week (deduplicate)
    cot_entries = cot[cot_sym]
    cot_weekly = []
    seen_weeks = set()
    for e in cot_entries:
        dt = datetime.strptime(e["date"], "%Y-%m-%d")
        if dt < datetime(2019, 1, 1):
            continue  # skip pre-2019 (no FX data for forward return)
        wk = dt.isocalendar()  # (year, week, day)
        if wk[1] in seen_weeks:
            continue
        seen_weeks.add(wk[1])
        cot_weekly.append({"date": dt, "net": e["net"]})

    if len(cot_weekly) < 30:
        print(f"SKIP {cot_sym}: too few COT weeks after 2019 filter: {len(cot_weekly)}")
        continue

    cot_weekly.sort(key=lambda x: x["date"])
    nets = [e["net"] for e in cot_weekly]

    # For each COT week, compute 1-wk forward FX return
    # COT date is Tuesday; use price at that Tuesday vs close 7 days later
    for i in range(len(nets) - 1):
        cot_date = cot_weekly[i]["date"]
        net = nets[i]
        # Get price at or just before cot_date
        past = df[df["time"] <= cot_date].tail(1)
        if past.empty:
            continue
        entry_price = past.iloc[0]["close"]
        # Get price 7 days after cot_date
        after = df[(df["time"] > cot_date) & (df["time"] <= cot_date + timedelta(days=7))]
        if after.empty:
            continue
        exit_price = after.iloc[0]["close"]
        ret = (exit_price - entry_price) / entry_price
        all_nets.append(net)
        all_fwd.append(ret)

if len(all_nets) >= 30:
    pooled_corr = np.corrcoef(all_nets, all_fwd)[0, 1]
    if np.isnan(pooled_corr):
        pooled_corr = 0.0
    ac = abs(pooled_corr)
    print(f"PRE-SCREEN pooled across {len(all_nets)} week pairs: corr={pooled_corr:.4f}, |corr|={ac:.4f}")
    if ac > 0.7:
        print("ANTI-REINCARNATE: |corr| > 0.7 → REJECT without backtest (dead feature)")
    elif ac <= 0.03:
        print("PRE-SCREEN STOP: |corr| ≤ 0.03 → full backtest NOT recommended (gate stopped)")
    else:
        print("PRE-SCREEN PASS: |corr| > 0.03 → proceed to hypothesis gen + backtest")
    # Write result
    result = {
        "n": len(all_nets),
        "pooled_corr": float(pooled_corr),
        "abs_corr": float(ac),
        "stop": True if ac <= 0.03 else False,
        "reject": True if ac > 0.7 else False,
        "details": {"weeks_analyzed": len(all_nets)}
    }
    out_path = "/home/user/.hermes/kanban/boards/tqa-fx-top/workspaces/t_0ef454a7/pre_screen_result.json"
    with open(out_path, "w") as _f:
        json.dump(result, _f, indent=2)
    print(f"Written result to {out_path}")
else:
    print(f"Insufficient data for pre-screen: n={len(all_nets)} pairs (need ≥30)")
    result = {"n": 0, "pooled_corr": None, "stop": True, "reject": False}
    out_path = "/home/user/.hermes/kanban/boards/tqa-fx-top/workspaces/t_0ef454a7/pre_screen_result.json"
    with open(out_path, "w") as _f:
        json.dump(result, _f, indent=2)
    print(f"Written result to {out_path}")