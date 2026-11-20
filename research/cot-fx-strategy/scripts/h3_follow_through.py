#!/usr/bin/env python3
"""H3: COT follow-through edge (Monday close).

When |z(non-commercial net)| >= 2.0 vs rolling 10-yr mean/std of weekly COT net:
   return = (next-week-Monday close / prior-Friday close) - 1   (weekend-start hold)
Direction = sign(z). Per-symbol WR/ROI/MDD, breakdown by side (long/short) and by year.

Per SPEC §69 gate: n, WR, t per side, by years, IS/OOS split, commission sensitivity.
"""
import json, glob, os, numpy as np, pandas as pd
from datetime import datetime, timedelta
import clickhouse_connect
from scipy import stats

COT_DIR = "/home/user/tmp/cot_raw"
CH_SYMBOL_MAP = {
    "EUR":"eurusd","GBP":"gbpusd","JPY":"usdjpy","CHF":"usdchf",
    "CAD":"usdcad","AUD":"audusd","NZD":"nzdusd",
}
COMMISSION = 0.0005        # round-trip (conservative; FX weekly hold)
ROLL_YEARS = 10            # rolling window for z
Z_THRESH = 2.0

ch = clickhouse_connect.get_client(host="10.0.0.60", port=8123, database="forex")

def load_daily(fx_sym):
    """Resample M1 Moscow bars -> daily close + weekday."""
    rows = ch.query(
        f"SELECT time, close FROM forex.bars WHERE symbol='{fx_sym}' ORDER BY time"
    ).result_rows
    df = pd.DataFrame(rows, columns=["time","close"])
    df["time"] = pd.to_datetime(df["time"]).dt.tz_localize(None)
    df["date"] = df["time"].dt.date
    daily = df.groupby("date")["close"].last().reset_index()
    daily["dow"] = pd.to_datetime(daily["date"]).dt.weekday  # Mon=0
    return daily

def load_cot_weekly(sym):
    """Weekly COT net: one per ISO week, ascending."""
    entries = json.load(open(os.path.join(COT_DIR, f"{sym}_cot.json")))
    rows = {}
    for e in entries:
        dt = datetime.strptime(e["date"], "%Y-%m-%d")
        iso = dt.isocalendar()
        key = (iso[0], iso[1])
        if key not in rows:
            rows[key] = {"date": dt, "net": float(e["net"])}
    out = sorted(rows.values(), key=lambda x: x["date"])
    return pd.DataFrame(out)

results = {}

for cot_sym, fx_sym in CH_SYMBOL_MAP.items():
    daily = load_daily(fx_sym)
    if daily.empty:
        print(f"SKIP {cot_sym}: no FX"); continue
    dmap = {r.date: r.close for _, r in daily.iterrows()}

    cot = load_cot_weekly(cot_sym)
    cot = cot.sort_values("date").reset_index(drop=True)
    nets = cot["net"].to_numpy()

    # Rolling z-score (ex-ante: only data before current week)
    rown = pd.Series(nets).rolling(ROLL_YEARS*52, min_periods=ROLL_YEARS*52).mean()
    rown = rown.shift(1)
    rows_ = pd.Series(nets).rolling(ROLL_YEARS*52, min_periods=ROLL_YEARS*52).std(ddof=0).shift(1)
    z = (pd.Series(nets) - rown) / rows_

    trades = []
    for i in range(len(cot)):
        z_i = z.iloc[i]
        if not np.isfinite(z_i) or abs(z_i) < Z_THRESH:
            continue
        # COT week anchored Tue -> that week's Friday close
        co_tue = cot.iloc[i]["date"].date()
        # Same ISO week's Friday (COT anchored Tuesday; Tue->Fri is 3 days later)
        friday = None
        for add in range(6):
            dd = co_tue + timedelta(days=add)
            if dd.weekday() == 4:  # Friday
                friday = dd
                break
        if friday is None or friday not in dmap:
            continue
        # next Monday (Monday of following ISO week)
        monday = friday + timedelta(days=3)
        if monday not in dmap:
            continue
        px_in = dmap[friday]
        px_out = dmap[monday]
        ret = (px_out - px_in) / px_in
        trades.append({
            "week": cot.iloc[i]["date"],
            "z": z_i, "dir": 1.0 if z_i > 0 else -1.0,
            "ret": ret, "year": cot.iloc[i]["date"].year,
        })

    if len(trades) < 5:
        print(f"SKIP {cot_sym}: too few extreme weeks n={len(trades)}")
        continue

    tdf = pd.DataFrame(trades)
    tdf["pnl"] = tdf["dir"] * tdf["ret"] - COMMISSION  # round-trip cost
    tdf["cum"] = (1 + tdf["pnl"]).cumprod()
    peak = tdf["cum"].cummax()
    tdf["mdd"] = (tdf["cum"] - peak) / peak

    def metrics(sub, label):
        if len(sub) == 0:
            return {"n":0}
        m = {}
        m["n"] = int(len(sub))
        m["win_rate"] = float((sub["pnl"] > 0).mean())
        m["total_roi"] = float(sub["cum"].iloc[-1] - 1)
        m["mdd"] = float(sub["mdd"].min())
        gross = sub["dir"]*sub["ret"]
        # one-sample t-test of mean directional gross return vs 0 (the edge test)
        if len(sub) > 2 and gross.std(ddof=1) > 0:
            m["t_stat"] = float(stats.ttest_1samp(gross, 0.0).statistic)
        else:
            m["t_stat"] = None
        m["mean_ret"] = float(sub["ret"].mean()); m["mean_pnl"]=float(sub["pnl"].mean())
        m["mean_gross"] = float((sub["dir"]*sub["ret"]).mean())
        m["label"] = label
        return m

    is_split = int(len(tdf)*0.6)
    by_year = tdf.groupby("year").apply(
        lambda g: {"n":int(len(g)),"wr":float((g["pnl"]>0).mean()),
                   "roi":float(g["cum"].iloc[-1]-1)}, include_groups=False
    ).to_dict()

    results[cot_sym] = {
        "n_total": int(len(tdf)),
        "n_long": int((tdf["dir"]>0).sum()),
        "n_short": int((tdf["dir"]<0).sum()),
        "full": metrics(tdf, "FULL"),
        "long": metrics(tdf[tdf["dir"]>0], "LONG"),
        "short": metrics(tdf[tdf["dir"]<0], "SHORT"),
        "is": metrics(tdf.iloc[:is_split], "IS"),
        "oos": metrics(tdf.iloc[is_split:], "OOS"),
        "by_year": {str(k):v for k,v in by_year.items()},
        "mean_ret_raw": float(tdf["ret"].mean()),
        "mean_gross_all": float((tdf["dir"]*tdf["ret"]).mean()),
    }

    print(f"\n=== {cot_sym}: n={len(tdf)} (L={results[cot_sym]['n_long']}/S={results[cot_sym]['n_short']})")
    m = results[cot_sym]["full"]
    t_s = f"{m['t_stat']:.2f}" if m["t_stat"] is not None else "NA"
    print(f"  FULL  WR={m['win_rate']:.1%} ROI={m['total_roi']:.2f} MDD={m['mdd']:.1%} t={t_s}")
    for side in ("long","short"):
        mm = results[cot_sym][side]
        if mm["n"]:
            print(f"  {side.upper():5} n={mm['n']} WR={mm['win_rate']:.1%} ROI={mm['total_roi']:.2f} MDD={mm['mdd']:.1%} mean_gross={mm['mean_gross']:.4f}")

out_path = "/home/user/.hermes/kanban/boards/tqa-fx-top/workspaces/t_5b8ff75c/h3_results.json"
with open(out_path,"w") as f:
    json.dump(results, f, indent=2)
print(f"\nWritten -> {out_path}")