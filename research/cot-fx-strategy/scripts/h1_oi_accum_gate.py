#!/usr/bin/env python3
"""H1: COT OI-accumulation mode gate backtest.

Hypothesis: z-score of weekly non-commercial NET GROWTH (Δnet) vs 10-yr rolling
mean/std generates edge as a regime gate.

Mechanism:
  Δnet_t        = net_t - net_{t-1}  (weekly growth of non-commercial net)
  rolling 10yr mean/std of Δnet up to (exclusive) current week
  z_t           = (Δnet_t - mean)/std
  signal        = sign(z_t) when |z_t| >= 2.0
  entry         = next weekly-bar open
  hold          = 1..4 weekly bars
  exit          = after N bars OR 1% intraday adverse move (weekly-bar hi/lo)
Baseline       = same gate WITHOUT COT: price-only reversion gate (z-score of
                 weekly price return, |z|>=2, direction = -sign(z)) with the
                 same entry/hold/exit.

Compare WR / ROI / CC-MDD gated(COI) vs ungated(price) per symbol + portfolio.

Per SPEC §58: commission 0.05% round-trip on FX.
Per SPEC §69: report per side (long/short separately).
"""
import json, glob, os, numpy as np, pandas as pd
from datetime import datetime
import clickhouse_connect

COT_DIR = "/home/user/tmp/cot_raw"
CH = clickhouse_connect.get_client(host="10.0.0.60", port=8123, database="forex")

FX_MAP = {"EUR":"eurusd","GBP":"gbpusd","JPY":"usdjpy","CHF":"usdchf",
          "CAD":"usdcad","AUD":"audusd","XAU":"xauusd"}
COMMISSION = 0.0005
Z_THRESH = 2.0
ROLL_WEEKS = 520
HOLDS = [1, 2, 3, 4]
ADV_STOP = 0.01

def iso_key(dt):
    i = dt.isocalendar()
    return f"{i[0]:04d}-{i[1]:02d}"

def load_cot_weekly(sym):
    entries = json.load(open(os.path.join(COT_DIR, f"{sym}_cot.json")))
    out, seen = [], set()
    for e in entries:
        dt = datetime.strptime(e["date"], "%Y-%m-%d")
        k = iso_key(dt)
        if k in seen:
            continue
        seen.add(k)
        out.append((k, float(e["net"])))
    out.sort(key=lambda x: x[0])
    return out

WEEK_Q = """
SELECT concat(toString(toISOYear(time)),'-',rightPad(toString(toISOWeek(time)),2,'0')) AS wk,
       argMin(open,time) AS open, max(high) AS high, min(low) AS low,
       argMax(close,time) AS close
FROM forex.bars WHERE symbol='{sym}' GROUP BY wk
"""

def load_weekly_bars(fx_sym):
    rows = CH.query(WEEK_Q.format(sym=fx_sym)).result_rows
    df = pd.DataFrame(rows, columns=["wk","open","high","low","close"])
    df = df.sort_values("wk").reset_index(drop=True)
    return df

def portfolio_metrics(trades):
    if not trades:
        return None
    df = pd.DataFrame(trades)
    df["net"] = df["ret"] - COMMISSION
    res = {}
    for side, g in df.groupby("side"):
        net = g["net"].to_numpy()
        cum = np.cumprod(1.0 + net)
        peak = np.maximum.accumulate(cum)
        mdd = float(np.min((cum-peak)/peak)) if len(cum) else 0.0
        res[side] = {"n": int(len(g)), "win_rate": float(np.mean(g["ret"] > COMMISSION)),
                     "total_roi": float(cum[-1]-1.0), "mdd": mdd}
    net_all = df["net"].to_numpy()
    cum = np.cumprod(1.0+net_all)
    peak = np.maximum.accumulate(cum)
    mdd_all = float(np.min((cum-peak)/peak)) if len(cum) else 0.0
    res["pooled"] = {"n": int(len(df)), "win_rate": float(np.mean(df["ret"] > COMMISSION)),
                     "total_roi": float(cum[-1]-1.0), "mdd": mdd_all}
    return res

def run_cot_gate(cot_series, weeks):
    """COT OI-accumulation gate. Follow sign(z) of Δnet."""
    # Δnet per iso-week
    dnet = {}
    prev = None
    for k, net in cot_series:
        if prev is not None:
            dnet[k] = net - prev
        prev = net
    wk_list = weeks["wk"].tolist()
    close_idx = {w: i for i, w in enumerate(wk_list)}
    keys = sorted(k for k in dnet if k in close_idx)
    vals = [dnet[k] for k in keys]
    # rolling z (exclusive-of-current), min 130 weeks (~2.5y) for std
    sig = {}
    for i, k in enumerate(keys):
        hist = vals[max(0, i-ROLL_WEEKS):i]
        if len(hist) < 130:
            sig[k] = None; continue
        m, s = float(np.mean(hist)), float(np.std(hist))
        if not s or np.isnan(s):
            sig[k] = None; continue
        z = (vals[i]-m)/s
        sig[k] = z if abs(z) >= Z_THRESH else None
    return execute(weeks, wk_list, close_idx, keys, sig, "cot")

def run_price_gate(weeks):
    """Price-only reversion gate. dir = -sign(z) of weekly return."""
    wk_list = weeks["wk"].tolist()
    close_idx = {w: i for i, w in enumerate(wk_list)}
    keys = wk_list
    rets = {}
    for i in range(1, len(keys)):
        rets[keys[i]] = (weeks.loc[i,"close"]-weeks.loc[i-1,"close"])/weeks.loc[i-1,"close"]
    sig = {}
    for i, k in enumerate(keys):
        hist = [rets[keys[j]] for j in range(max(1,i-ROLL_WEEKS), i)]
        if len(hist) < 130:
            sig[k] = None; continue
        m, s = float(np.mean(hist)), float(np.std(hist))
        if not s or np.isnan(s):
            sig[k] = None; continue
        z = (rets[k]-m)/s
        sig[k] = z if abs(z) >= Z_THRESH else None
    return execute(weeks, wk_list, close_idx, keys, sig, "price")

def execute(weeks, wk_list, close_idx, keys, sig, mode):
    trades = []
    opens = weeks["open"].to_numpy()
    highs = weeks["high"].to_numpy()
    lows = weeks["low"].to_numpy()
    closes = weeks["close"].to_numpy()
    for k in keys:
        z = sig.get(k)
        if z is None:
            continue
        ei = close_idx.get(k)
        if ei is None or ei+1 >= len(wk_list):
            continue
        entry = opens[ei+1]
        side = 1.0 if z > 0 else -1.0
        if mode == "price":
            side = -side
        for N in HOLDS:
            i1 = min(ei+1+N, len(wk_list))
            exit_price, held = None, 0
            for j in range(ei+1, i1):
                if side > 0:
                    adverse = (lows[j]-entry)/entry <= -ADV_STOP
                else:
                    adverse = (highs[j]-entry)/entry >= ADV_STOP
                if adverse:
                    exit_price = entry*(1 + (-ADV_STOP if side>0 else ADV_STOP))
                    held = j-(ei+1)+1
                    break
                exit_price = closes[j]
                held = j-(ei+1)+1
            if exit_price is None:
                continue
            ret = side*(exit_price-entry)/entry
            trades.append({"wk_entry": k, "ret": ret,
                           "side": "long" if side>0 else "short", "hold": held})
    return trades

all_results = {}
for cot_sym, fx_sym in FX_MAP.items():
    cot_series = load_cot_weekly(cot_sym)
    weeks = load_weekly_bars(fx_sym)
    if weeks.empty or len(weeks) < 60:
        print(f"SKIP {cot_sym}: few weekly bars {len(weeks)}"); continue
    t_cot = run_cot_gate(cot_series, weeks)
    t_price = run_price_gate(weeks)
    mc, mp = portfolio_metrics(t_cot), portfolio_metrics(t_price)
    all_results[cot_sym] = {"weeks": int(len(weeks)),
                            "cot_oi_gate": mc, "price_baseline": mp}
    print(f"\n=== {cot_sym}/{fx_sym} ({len(weeks)} weeks) ===")
    for label, m in [("COT-OI", mc), ("PRICE", mp)]:
        if m is None:
            print(f"  {label}: no valid signals"); continue
        p = m["pooled"]
        print(f"  {label} pooled: n={p['n']} WR={p['win_rate']:.1%} ROI={p['total_roi']:.2f} MDD={p['mdd']:.2%}")
        for s in ("long","short"):
            if s in m:
                ss = m[s]
                print(f"      {s}: n={ss['n']} WR={ss['win_rate']:.1%} ROI={ss['total_roi']:.2f} MDD={ss['mdd']:.2%}")

out_path = "/home/user/.hermes/kanban/boards/tqa-fx-top/workspaces/t_e300b5ae/h1_oi_accum_results.json"
os.makedirs(os.path.dirname(out_path), exist_ok=True)
with open(out_path, "w") as f:
    json.dump(all_results, f, indent=2, default=str)
print(f"\nWritten to {out_path}")