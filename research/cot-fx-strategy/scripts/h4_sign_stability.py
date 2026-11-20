#!/usr/bin/env python3
"""H4: COT sign stability across annual epochs (2010-2026).

Mechanism (SPEC §37): For each COT symbol, compute z = (net - trailing_mean)/trailing_std
of weekly net (10-yr rolling window, causal). Split z-series into ≥2 independent epochs
(2010-2018, 2019-2026). Verify sign stability: median z-sign does NOT flip across epochs.
If edge holds only in one epoch → regime artifact, not strategy.

COT-only (no FX), 9 symbols × 880 records. Reports per-symbol + pooled.
"""
import json, glob, os, numpy as np, pandas as pd
from datetime import datetime

COT_DIR = "/home/user/tmp/cot_raw"
EPOCHS = [
    ("2010-2018", lambda y: 2010 <= y <= 2018),
    ("2019-2026", lambda y: 2019 <= y <= 2026),
]
ROLL_WINDOW_YEARS = 10
MIN_PERIODS = 20  # weeks before z is considered valid (causal warm-up)
SIGMA_Z_THRESH = 2.0  # extreme regime level (SPEC §21)

def load_cot():
    cot = {}
    for f in sorted(glob.glob(os.path.join(COT_DIR, "*_cot.json"))):
        sym = os.path.basename(f).split("_")[0]
        cot[sym] = json.load(open(f))
    return cot

def z_sign_stable(z_vals, years):
    """Return per-epoch median-z sign stability verdict for one symbol's weekly z series."""
    per_epoch = {}
    for name, yearmask in EPOCHS:
        idx = np.array([yearmask(int(y)) for y in years])
        zz = np.array(z_vals, dtype=float)[idx]
        per_epoch[name] = {
            "n_weeks": int(len(zz)),
            "median_z": float(np.median(zz)),
            "mean_z": float(np.mean(zz)),
            "sign": int(np.sign(np.median(zz))) if len(zz) else 0,
            "pct_positive": float(np.mean(zz > 0)),
            "pct_extreme": float(np.mean(np.abs(zz) >= SIGMA_Z_THRESH)),
        }
    # Sign stability: the SAME signed median (non-zero) must hold across all valid epochs
    signs = [e["sign"] for e in per_epoch.values() if e["n_weeks"] > 0]
    stable = bool(signs) and signs[0] != 0 and all(s == signs[0] for s in signs)
    return per_epoch, stable, signs

def main():
    cot = load_cot()
    results = {}

    for sym in sorted(cot):
        entries = sorted(cot[sym], key=lambda e: e["date"])
        df = pd.DataFrame(entries)
        df["date"] = pd.to_datetime(df["date"])
        df["year"] = df["date"].dt.year
        df = df.sort_values("date").reset_index(drop=True)
        net = df["net"].astype(float)

        # Causal 10-yr rolling z: mean/std over trailing window (expanding until window full)
        win = ROLL_WINDOW_YEARS * 52  # ~10 yr of weekly bars
        roll_mean = net.rolling(window=win, min_periods=MIN_PERIODS).mean()
        roll_std = net.rolling(window=win, min_periods=MIN_PERIODS).std()
        z = (net - roll_mean) / roll_std
        # Drop bars without enough warm-up (z not yet valid) — causal, no look-ahead
        valid_mask = roll_std.notna() & (roll_std > 0)
        z_vals = z[valid_mask].values
        years = df["year"][valid_mask].values

        per_epoch, stable, valid_epochs = z_sign_stable(z_vals, years)
        print(f"\n=== {sym} (valid z weeks={len(z_vals)}) ===")
        for name, e in per_epoch.items():
            if e["n_weeks"]:
                print(f"  [{name}] n={e['n_weeks']:4d} med_z={e['median_z']:+.3f} "
                      f"sign={e['sign']:+d} pct_pos={e['pct_positive']:.0%} pct_|z|>=2={e['pct_extreme']:.0%}")
            else:
                print(f"  [{name}] no weeks")
        print(f"  -> sign stability across epochs: {'STABLE' if stable else 'FLIP'}")

        results[sym] = {"per_epoch": per_epoch, "sign_stable": stable, "n_valid_z": len(z_vals)}

    # Pooled: per-symbol epoch-median signs aggregated to majority per epoch
    pooled_signs = {}
    for name, _ in EPOCHS:
        syms_sig = [results[s]["per_epoch"][name]["sign"] for s in results
                    if results[s]["per_epoch"][name]["n_weeks"] > 0]
        pooled_signs[name] = {
            "n_symbols_sign_pos": sum(1 for s in syms_sig if s > 0),
            "n_symbols_sign_neg": sum(1 for s in syms_sig if s < 0),
            "n_symbols_zero": sum(1 for s in syms_sig if s == 0),
            "pooled_median_sign": int(np.sign(np.median(syms_sig))) if syms_sig else 0,
        }

    # Overall pooled verdict: majority symbol sign per epoch, check no flip across epochs
    e0 = pooled_signs[EPOCHS[0][0]]["pooled_median_sign"]
    e1 = pooled_signs[EPOCHS[1][0]]["pooled_median_sign"]
    pooled_stable = (e0 != 0 and e1 != 0 and e0 == e1)

    print("\n" + "=" * 70)
    print("POOLED SIGN STABILITY (per-epoch majority of per-symbol median signs)")
    print("=" * 70)
    for name, ps in pooled_signs.items():
        print(f"[{name}] pos={ps['n_symbols_sign_pos']} neg={ps['n_symbols_sign_neg']} "
              f"zero={ps['n_symbols_zero']} pooled_median_sign={ps['pooled_median_sign']:+d}")
    print(f"-> POOLED sign stable across epochs: {'STABLE' if pooled_stable else 'FLIP'}")

    print("\n" + "=" * 70)
    print("VERDICT (SPEC §37: ✜ стабильность знака med — не флипает через ≥2 независимых эпохи)")
    print("=" * 70)
    stable_syms = {s for s, r in results.items() if r["sign_stable"]}
    flips = {s for s, r in results.items() if not r["sign_stable"]}
    print(f"Symbols STABLE: {sorted(stable_syms)}")
    print(f"Symbols FLIP  : {sorted(flips)}")
    print(f"-> Per-symbol: {len(stable_syms)}/{len(results)} stable | Pooled: {'STABLE' if pooled_stable else 'FLIP'}")
    verdict = "PASS" if (len(stable_syms) >= 2 and pooled_stable) else "FAIL"
    print(f"-> H4 VERDICT: {verdict}")

    out = {
        "hypothesis": "H4 COT sign stability across epochs",
        "epochs": [e[0] for e in EPOCHS],
        "per_symbol": {s: {"sign_stable": r["sign_stable"], "n_valid_z": r["n_valid_z"],
                            "per_epoch": r["per_epoch"]} for s, r in results.items()},
        "pooled": {
            "per_epoch_majority": pooled_signs,
            "sign_stable": pooled_stable,
            "stable_symbols": sorted(stable_syms),
            "flip_symbols": sorted(flips),
        },
        "verdict": verdict,
        "interpretation": ("Edge not a regime artifact: median z-sign holds across epochs"
                           if verdict == "PASS" else
                           "Regime artifact: median z-sign flips across epochs → not a strategy"),
    }
    out_path = "/home/user/.hermes/kanban/boards/tqa-fx-top/attachments/t_3d6ba42a/h4_sign_stability.json"
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w") as _f:
        json.dump(out, _f, indent=2)
    print(f"\nWritten result to {out_path}")

if __name__ == "__main__":
    main()