#!/usr/bin/env python3
"""H2: COT extreme positions standalone gate backtest.

Hypothesis: z-score of weekly non-commercial NET LEVEL (not Δnet, not accumulation
tracking) vs 10-yr rolling mean/std generates edge as a standalone regime gate.

Mechanism:
  z_t           = (net_t - roll_mean)/roll_std   over 10-yr window, exclusive-of-current
  signal        = sign(z_t) when |z_t| >= 2.0
  entry         = next weekly-bar open
  hold          = 1..4 weekly bars
  exit          = after N bars OR 1% intraday adverse move (minute-bar path)
Baseline       = same gate WITHOUT COT: price-only reversion gate (z-score of
                 weekly price return, |z|>=2, direction = -sign(z)), same entry/hold/exit.

This isolates the COT extreme-position edge alone — no OI-accumulation tracking
(that is H1). Compare WR/ROI/CC-MDD gated(COT) vs ungated(price) per symbol + portfolio.

Per SPEC §58 commission 0.05% round-trip (FX measured-spread caveat noted).
Per SPEC §69 report per side (long/short separately), IS/OOS split.
"""
import json, glob, os, numpy as np, pandas as pd
from datetime import datetime, timedelta
import clickhouse_connect

COT_DIR = "/home/user/tmp/cot_raw"
CH = clickhouse_connect.get_client(host="10.0.0.60", port=8123, database="forex")

# COT symbol -> CH bars symbol (lowercase NZD lacks FX overlap pre-2025-07)
FX_MAP = {"EUR":"eurusd","GBP":"gbpusd","JPY":"usdjpy","CHF":"usdchf",
          "CAD":"usdcad","AUD":"audusd","XAU":"xauusd"}
COMMISSION = 0.0005  # 0.05% round-trip per SPEC §58
Z_THRESH = 2.0
ROLL_WEEKS = 520        # 10 years of weekly net
HOLDS = [1, 2, 3, 4]    # N weekly bars to hold
ADV_STOP = 0.01         # 1% intraday adverse move stop

# ---------------------------------------------------------------------------
def iso_key(dt):
    iso = dt.isocalendar()
    return f"{iso[0]}-{iso[1]:02d}"

def load_cot_weekly(sym):
    """Weekly COT net series deduped by ISO year-week. Returns sorted [(date, net)]."""
    entries = json.load(open(os.path.join(COT_DIR, f"{sym}_cot.json")))
    out, seen = [], set()
    for e in entries:
        dt = datetime.strptime(e["date"], "%Y-%m-%d")
        k = iso_key(dt)
        if k in seen:
            continue
        seen.add(k)
        out.append((dt, float(e["net"])))
    out.sort(key=lambda x: x[0])
    return out

def load_weekly_bars(fx_sym):
    """Weekly bars from 1-min CH data: group by ISO year-week.
    open first, high max, low min, close last. Returns DataFrame indexed by iso_key."""
    rows = CH.query(
        f"SELECT time, open, high, low, close FROM forex.bars WHERE symbol='{fx_sym}' ORDER BY time"
    ).result_rows
    df = pd.DataFrame(rows, columns=["time","open","high","low","close"])
    df["time"] = pd.to_datetime(df["time"]).dt.tz_localize(None)
    df["wk"] = df["time"].map(iso_key)
    g = df.groupby("wk").agg(open=("open","first"), high=("high","max"),
                             low=("low","min"), close=("close","last"),
                             wk_end=("time","max")).reset_index()
    g = g.sort_values("wk_end").reset_index(drop=True)
    return g

def portfolio_metrics(trades, comm=COMMISSION):
    if not trades:
        return None
    df = pd.DataFrame(trades)
    df["net"] = df["ret"] - comm
    res = {}
    for side, g in df.groupby("side"):
        net = g["net"].to_numpy()
        cum = np.cumprod(1.0 + net)
        peak = np.maximum.accumulate(cum)
        mdd = float(np.min((cum-peak)/peak)) if len(cum) else 0.0
        res[side] = {"n": int(len(g)),
                     "win_rate": float(np.mean(g["ret"] > comm)),
                     "total_roi": float(cum[-1]-1.0), "mdd": mdd}
    net_all = df["net"].to_numpy()
    cum = np.cumprod(1.0+net_all)
    peak = np.maximum.accumulate(cum)
    mdd_all = float(np.min((cum-peak)/peak)) if len(cum) else 0.0
    res["pooled"] = {"n": int(len(df)),
                     "win_rate": float(np.mean(df["ret"] > comm)),
                     "total_roi": float(cum[-1]-1.0), "mdd": mdd_all}
    return res

def run_gate(sym, fx_sym, net_series, weeks, mode):
    """Backtest one gate. mode in {'cot' (net-level extreme), 'price' (reversion)}.
    Returns list of closed trades + signal stats."""
    trades = []
    wk_list = weeks["wk"].tolist()
    close_idx = {w: i for i, w in enumerate(wk_list)}
    wrows = {w: weeks.loc[weeks["wk"]==w].iloc[0] for w in wk_list}  # O(1) week lookup

    if mode == "cot":
        # net LEVEL series aligned by iso-key
        net = {k: v for dt, v in net_series for k in [iso_key(dt)]}
        keys = sorted(k for k in net if k in close_idx)
        vals = [net[k] for k in keys]
        sig = {}
        for i, k in enumerate(keys):
            hist = vals[max(0, i-ROLL_WEEKS):i]
            if len(hist) < 130:  # ~2.5yr min stable std
                sig[k] = None
                continue
            m, s = float(np.mean(hist)), float(np.std(hist))
            if s == 0 or np.isnan(s):
                sig[k] = None
                continue
            z = (vals[i] - m) / s
            sig[k] = z
    else:  # price-only reversion gate (naive same-extremum without COT)
        opens = {w: v for w, v in zip(weeks["wk"], weeks["open"])}
        closes = {w: v for w, v in zip(weeks["wk"], weeks["close"])}
        keys = sorted(close_idx.keys())
        # weekly log return per week index
        rets = [0.0]
        for i in range(1, len(keys)):
            rets.append((closes[keys[i]] - closes[keys[i-1]]) / closes[keys[i-1]])
        rets = np.array(rets)
        sig = {}
        for i, k in enumerate(keys):
            lo = max(0, i-ROLL_WEEKS)
            hist = rets[lo:i]
            if len(hist) < 130:
                continue
            m, s = float(hist.mean()), float(hist.std())
            if s > 0 and not np.isnan(s):
                z = (rets[i]-m)/s
                sig[k] = z

    for i, k in enumerate(keys):
        z = sig.get(k)
        if z is None or abs(z) < Z_THRESH:
            continue
        if k not in close_idx:
            continue
        ei = close_idx[k]
        if ei + 1 >= len(wk_list):
            continue
        next_open = wrows[wk_list[ei+1]]["open"]
        side = 1.0 if z > 0 else -1.0   # COT: follow sign(z)
        if mode == "price":
            side = -side               # price: mean-reversion, opposite extreme
        for N in HOLDS:
            i0 = ei + 1
            i1 = min(i0 + N, len(wk_list))
            exit_price, held = None, 0
            for j in range(i0, i1):
                wrow = wrows[wk_list[j]]
                if side > 0:
                    adverse = (wrow["low"] - next_open)/next_open <= -ADV_STOP
                else:
                    adverse = (wrow["high"] - next_open)/next_open >= ADV_STOP
                if adverse:
                    exit_price = next_open*(1 + (-ADV_STOP if side>0 else ADV_STOP))
                    held = j - i0 + 1
                    break
                exit_price = wrow["close"]
                held = j - i0 + 1
            if exit_price is None:
                continue
            ret = side*(exit_price - next_open)/next_open
            trades.append({"wk_entry": k, "wk_exit": wk_list[i0+held-1],
                           "ret": ret, "side": "long" if side>0 else "short",
                           "hold": held})
    return trades

# ---------------------------------------------------------------------------
all_results = {}
for cot_sym, fx_sym in FX_MAP.items():
    net_series = load_cot_weekly(cot_sym)
    weeks = load_weekly_bars(fx_sym)
    if weeks.empty or len(weeks) < 60:
        print(f"SKIP {cot_sym}: too few weekly bars {len(weeks)}")
        continue
    t_cot = run_gate(cot_sym, fx_sym, net_series, weeks, "cot")
    t_price = run_gate(cot_sym, fx_sym, net_series, weeks, "price")
    # IS/OOS split: first 60% IS, rest OOS (FX data 2019-2026, weekly)
    n = len(t_cot)
    sp = int(n*0.6)
    t_is, t_oos = t_cot[:sp], t_cot[sp:]
    mc = portfolio_metrics(t_cot)
    mp = portfolio_metrics(t_price)
    mi_is = portfolio_metrics(t_is)
    mi_oos = portfolio_metrics(t_oos)
    all_results[cot_sym] = {
        "weeks": int(len(weeks)),
        "cot_extreme_gate": mc,
        "price_baseline": mp,
        "is": mi_is, "oos": mi_oos,
    }
    print(f"\n=== {cot_sym}/{fx_sym} ({len(weeks)} weeks, cot n={n}) ===")
    for label, m in [("COT-EXTREME", mc), ("PRICE", mp)]:
        if m is None:
            print(f"  {label}: no valid signals")
            continue
        p = m["pooled"]
        print(f"  {label} pooled: n={p['n']} WR={p['win_rate']:.1%} ROI={p['total_roi']:.2f} MDD={p['mdd']:.2%}")
        for s in ("long","short"):
            if s in m:
                ss = m[s]
                print(f"      {s}: n={ss['n']} WR={ss['win_rate']:.1%} ROI={ss['total_roi']:.2f} MDD={ss['mdd']:.2%}")
    if mi_is and mi_is.get("pooled"):
        print(f"  IS(n={mi_is['pooled']['n']}): ROI={mi_is['pooled']['total_roi']:.2f} WR={mi_is['pooled']['win_rate']:.1%} | "
              f"OOS(n={mi_oos['pooled']['n']}): ROI={mi_oos['pooled']['total_roi']:.2f} WR={mi_oos['pooled']['win_rate']:.1%}")

# Write results
out_path = "/home/user/.hermes/kanban/boards/tqa-fx-top/workspaces/t_2904d5c8/h2_extreme_gate_results.json"
os.makedirs(os.path.dirname(out_path), exist_ok=True)
with open(out_path, "w") as _f:
    json.dump(all_results, _f, indent=2, default=str)
print(f"\nWritten to {out_path}")