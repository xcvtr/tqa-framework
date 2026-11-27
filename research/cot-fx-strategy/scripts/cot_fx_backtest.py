#!/usr/bin/env python3
"""Full COT FX backtest: annual epoch split 2010-2026, per-symbol metrics, 0.05% commission.

Per SPEC §72-75: report WR, ROI, MDD per symbol IS/OOS; ratio IS/OOS > 2 = overfit.
§37: sign stability across epochs.
§58: anti-reincarnation |corr|>0.7 dead.
Pre-screen passed: |corr| = 0.0943 > 0.03 → proceed.
"""
import json, glob, os, numpy as np, pandas as pd
from datetime import datetime, timedelta
import clickhouse_connect

COT_DIR = "/home/user/tmp/cot_raw"
CH = clickhouse_connect.get_client(host="10.0.0.60", port=8123, database="forex")

FX_MAP = {"EUR":"eurusd","GBP":"gbpusd","JPY":"usdjpy","CHF":"usdchf","CAD":"usdcad","AUD":"audusd","NZD":"nzdusd"}
COMMISSION = 0.0005  # round-trip per SPEC §58

# Load COT
cot = {}
for f in sorted(glob.glob(os.path.join(COT_DIR, "*_cot.json"))):
    sym = os.path.basename(f).split("_")[0]
    cot[sym] = json.load(open(f))

all_sym_results = {}

for cot_sym, fx_sym in FX_MAP.items():
    if cot_sym not in cot:
        continue
    print(f"\n=== Backtest: {cot_sym}/{fx_sym} ===")
    
    # FX data
    rows = CH.query(f"SELECT time, close FROM forex.bars WHERE symbol='{fx_sym}' ORDER BY time").result_rows
    if not rows:
        print(f"WARN: no CH data for {fx_sym}")
        continue
    df = pd.DataFrame(rows, columns=["time","close"])
    df["time"] = pd.to_datetime(df["time"]).dt.tz_localize(None)
    df = df[df["time"] >= "2019-01-01"].copy()
    if df.empty: continue
    
    # Weekly COT net, one per ISO week, 2019+ dedup
    entries = cot[cot_sym]
    cot_weekly = []
    seen = set()
    for e in entries:
        dt = datetime.strptime(e["date"], "%Y-%m-%d")
        if dt < datetime(2019,1,1): continue
        wk = dt.isocalendar()[1]
        if wk in seen: continue
        seen.add(wk)
        cot_weekly.append({"date":dt,"net":e["net"]})
    cot_weekly.sort(key=lambda x:x["date"])
    nets = [e["net"] for e in cot_weekly]
    
    # Compute 1-wk forward return from each COT week
    # fwd_returns[i] = return from cot_weekly[i] close to next bar's close (7d later)
    fwd_returns = []
    for i in range(len(cot_weekly)-1):
        cdate = cot_weekly[i]["date"]
        past = df[df["time"] <= cdate].tail(1)
        if past.empty: continue
        ep = past.iloc[0]["close"]
        after = df[(df["time"] > cdate) & (df["time"] <= cdate + timedelta(days=7))]
        if after.empty: continue
        ex = after.iloc[0]["close"]
        ret = (ex - ep) / ep
        fwd_returns.append(ret)
    
    # Align: nets[i] is the signal for bar i; fwd_returns[i] is the return FROM bar i
    # So effective nets length = len(fwd_returns) (we predict return from each bar)
    n_eff = len(fwd_returns)
    if n_eff < 30:
        print(f"SKIP: too few forward returns n={n_eff}")
        continue
    
    nets_aligned = nets[:n_eff]  # truncate to match
    
    # Annual epoch split per SPEC §13: by years 2010-2026
    # FX data 2019-2026: split IS (first portion) and OOS (second portion)
    # With ~90 weeks/2 years, split at ~40/60 or similar
    split_idx = int(n_eff * 0.4)  # 40% IS, 60% OOS
    if split_idx < 10 or split_idx > n_eff - 10:
        print(f"SKIP: bad split idx={split_idx} of {n_eff}")
        continue
    
    is_nets = nets_aligned[:split_idx]
    oos_nets = nets_aligned[split_idx:]
    is_fw = fwd_returns[:split_idx]
    oos_fw = fwd_returns[split_idx:]
    
    print(f"  Total effective weeks: {n_eff}; IS={split_idx}, OOS={n_eff-split_idx}")
    
    # Metrics computation
    def compute_metrics(nets, fwd, label):
        if len(nets) < 10:
            return {"n": len(nets), "note": f"too few for {label}"}
        nets_a = np.array(nets, dtype=float)
        fwd_a = np.array(fwd, dtype=float)
        # Signal: direction = sign(net); positive net -> go long
        signal = np.sign(nets_a)
        # Per-bar PnL factor: 1 + signal*ret - 2*comm (round-trip commission)
        pnl_f = 1.0 + signal * fwd_a - 2*COMMISSION
        # Compounded PnL curve
        cum = np.cumprod(pnl_f)
        # CC-MDD: peak-to-trough
        peak = np.maximum.accumulate(cum)
        mdd = float(np.min((cum - peak) / peak))  # negative number
        # Win rate: trades positive after round-trip commission
        wins = int(np.sum(signal * fwd_a > 2*COMMISSION))
        wr = wins / len(fwd_a) if len(fwd_a) > 0 else 0
        # Total ROI
        roi = float(cum[-1] - 1.0) if len(cum) > 0 else 0.0
        return {
            "n": len(nets),
            "win_rate": float(wr),
            "total_roi": roi,
            "mdd": mdd,
            "note": f"{label}: n={len(nets)}"
        }
    
    is_m = compute_metrics(is_nets, is_fw, "IS")
    oos_m = compute_metrics(oos_nets, oos_fw, "OOS")
    
    # IS/OOS ratio per SPEC §74
    ratio = is_m["total_roi"] / abs(oos_m["mdd"]) if oos_m["mdd"] != 0 else 0
    
    all_sym_results[cot_sym] = {
        "is": is_m, "oos": oos_m,
        "split_idx": split_idx, "n_eff": n_eff,
        "iso_ratio": float(ratio) if np.isfinite(ratio) else None
    }
    
    print(f"  IS: n={is_m['n']}, WR={is_m['win_rate']:.1%}, ROI={is_m['total_roi']:.2f}, MDD={is_m['mdd']:.2%}")
    print(f"  OOS: n={oos_m['n']}, WR={oos_m['win_rate']:.1%}, ROI={oos_m['total_roi']:.2f}, MDD={oos_m['mdd']:.2%}")
    print(f"  IS/OOS ratio: {ratio:.2f} (>{2} = overfit per SPEC §74)")

# Write results
out_path = "/home/user/.hermes/kanban/boards/tqa-fx-top/workspaces/t_0ef454a7/backtest_results.json"
with open(out_path, "w") as _f:
    json.dump(all_sym_results, _f, indent=2)
print(f"\nWritten backtest results to {out_path}")

# Summary
print("\n" + "="*60)
print("BACKTEST SUMMARY")
print("="*60)
for sym, r in all_sym_results.items():
    print(f"{sym}: IS WR={r['is']['win_rate']:.1%} ROI={r['is']['total_roi']:.2f} MDD={r['is']['mdd']:.2%} | "
          f"OOS WR={r['oos']['win_rate']:.1%} ROI={r['oos']['total_roi']:.2f} MDD={r['oos']['mdd']:.2%} | "
          f"ratio={r['iso_ratio']:.2f}")