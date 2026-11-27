#!/usr/bin/env python3
"""H6-fibretr: эффект пирамидинга и трейлинга отдельно, ВЕКТОРИЗАЦИЯ.

Логика полностью та же, что в порте fibretr_backtest.py (детект, вход both,
выход session-end). Добавляем per-event векторный расчёт:

TRAIL:  running_max/min по окну [pos+1..end], трейлинг T*ATR от пика
        после активации act*ATR. Выход по стопу или конец сессии.
PYR:    доливка каждые P*ATR от последней цены входа, до N добавок; выход всех
        в конец сессии. PnL = сумма по (1+N) позициям.

Все расчёты — numpy (maximum.accumulate / минимумы), без Python-циклов по барам.
Output: research/h6-fibretr/ampl_vect.json
"""
import sys
import numpy as np
import pandas as pd

sys.path.insert(0, '/home/user/projects/tqa-f')
from strategies.trend_sma.data_provider import load_ticker_bars
from strategies.fibretr.detect import detect
from tqa_f.data.forex_specs import SPECS, QUOTE_MAP

PIP = {'usdjpy': 0.01, 'audjpy': 0.01, 'gbpjpy': 0.01, 'eurjpy': 0.01, 'xauusd': 0.01}
COMMISSION = {'eurusd': 1.0, 'gbpusd': 1.0, 'usdchf': 1.0, 'usdcad': 1.0, 'audusd': 1.0,
              'usdjpy': 0.6, 'audjpy': 2.0, 'gbpjpy': 2.0, 'eurjpy': 2.0, 'eurgbp': 2.0,
              'euraud': 2.0, 'nzdusd': 2.0, 'xauusd': 35.0}
PAIRS = ['audusd', 'audjpy', 'eurgbp', 'eurjpy', 'eurusd', 'gbpjpy', 'gbpusd',
         'usdcad', 'usdchf', 'usdjpy', 'nzdusd', 'euraud', 'xauusd']
TRAILS = [0.5, 1.0, 1.5, 2.0]
ACTS = [0.5, 1.0]
PYRS = [0.5, 1.0, 1.5]
PYR_MAX = [1, 2]

def ps(p): return PIP.get(p, 0.0001)

def pip_cost_usd(pair, prc):
    spec = SPECS[pair]; contract = spec[0]; pip = ps(pair)
    quote = QUOTE_MAP.get(pair, 'USD')
    cvt = 1.0
    if quote != 'USD':
        cvt = prc if pair[3:] == 'USD' else (1.0 / prc if prc > 0 else np.nan)
    return contract * pip * cvt

def tstat(vals):
    v = np.asarray(vals, dtype=float); v = v[~np.isnan(v)]
    if len(v) < 2: return 0.0
    m, sd = float(np.mean(v)), float(np.std(v, ddof=1))
    return 0.0 if sd <= 0 else m / (sd / np.sqrt(len(v)))

def run_pair(pair, bars, X, entry, L, rat, atr_n):
    if not bars: return None
    events = detect(bars, {'X': X, 'entry': entry, 'L': L, 'rat': rat, 'atr_n': atr_n})
    if not events: return None
    ts = np.array([int(b['ts'].timestamp()) for b in bars], dtype='int64')
    hi = np.array([b['hi'] for b in bars], dtype='float64')
    lo = np.array([b['lo'] for b in bars], dtype='float64')
    cl = np.array([b['prc'] for b in bars], dtype='float64')
    op = np.array([b['opn'] for b in bars], dtype='float64')
    p = ps(pair); comm = COMMISSION.get(pair, 1.0)
    prev_c = np.concatenate([[cl[0]], cl[:-1]])
    tr = np.maximum(hi - lo, np.maximum(np.abs(hi - prev_c), np.abs(lo - prev_c)))
    atr = np.convolve(tr, np.ones(14) / 14, mode='same')
    res = {f'trail_{a}_{t}': [] for t in TRAILS for a in ACTS}
    res.update({f'pyr_{pct}_{m}': [] for pct in PYRS for m in PYR_MAX})
    res['base'] = []
    for e in events:
        t = int(e['idx_impulse'])
        if t < 0 or t >= len(cl) - 1: continue
        ddir = 1 if e['direction'] == 'LONG' else -1
        hh, ll = float(e['hh']), float(e['ll'])
        if not (np.isfinite(hh) and np.isfinite(ll)) or hh <= ll: continue
        end_dt = e['sess_end_ts']
        end_ep = int(end_dt.replace(tzinfo=__import__('datetime').timezone.utc).timestamp())
        end_idx = int(np.searchsorted(ts, end_ep, side='left')) - 1
        if end_idx <= t: continue
        w = slice(t + 1, end_idx + 1)
        rmin = np.minimum.accumulate(lo[w]); rmax = np.maximum.accumulate(hi[w])
        f = X / 100.0; rng = hh - ll
        lvl = hh - f * rng if ddir == 1 else ll + f * rng
        if ddir == 1:
            lim_pos = int(np.searchsorted(-rmin, -lvl, side='left'))
            lim_ok = lim_pos < len(rmin) and rmin[lim_pos] <= lvl
            bo_pos = int(np.searchsorted(rmax, hh, side='right'))
            bo_ok = bo_pos < len(rmax) and rmax[bo_pos] > hh
        else:
            lim_pos = int(np.searchsorted(rmax, lvl, side='left'))
            lim_ok = lim_pos < len(rmax) and rmax[lim_pos] >= lvl
            bo_pos = int(np.searchsorted(-rmin, -ll, side='right'))
            bo_ok = bo_pos < len(rmin) and rmin[bo_pos] < ll
        if not ((entry == 'limit' and lim_ok) or (entry == 'breakout' and bo_ok) or
                (entry == 'both' and (lim_ok or bo_ok))): continue
        pos = lim_pos if lim_ok else bo_pos
        entry_px = lvl if lim_ok else (hh if ddir == 1 else ll)
        cost = pip_cost_usd(pair, entry_px)
        atr0 = float(atr[t]) if np.isfinite(atr[t]) else float(atr[end_idx])
        if not np.isfinite(atr0) or atr0 <= 0: atr0 = 0.0001

        # BASE
        res['base'].append(((cl[end_idx] - entry_px) * ddir / p - comm) * cost)

        seg_lo = lo[pos + 1:end_idx + 1]; seg_hi = hi[pos + 1:end_idx + 1]
        if len(seg_lo) == 0: continue
        # TRAIL (векторно)
        if ddir == 1:
            runmax = np.maximum.accumulate(seg_hi)
            for a in ACTS:
                for tT in TRAILS:
                    px_out = None
                    act = runmax - entry_px >= a * atr0
                    if act.any():
                        hit = act & (seg_lo <= runmax - tT * atr0)
                        if hit.any():
                            i = int(np.argmax(hit))
                            px_out = runmax[i] - tT * atr0
                    if px_out is None: px_out = cl[end_idx]
                    res[f'trail_{a}_{tT}'].append(((px_out - entry_px) * ddir / p - comm) * cost)
        else:
            runmin = np.minimum.accumulate(seg_lo)
            for a in ACTS:
                for tT in TRAILS:
                    px_out = None
                    act = entry_px - runmin >= a * atr0
                    if act.any():
                        hit = act & (seg_hi >= runmin + tT * atr0)
                        if hit.any():
                            i = int(np.argmax(hit))
                            px_out = runmin[i] + tT * atr0
                    if px_out is None: px_out = cl[end_idx]
                    res[f'trail_{a}_{tT}'].append(((px_out - entry_px) * ddir / p - comm) * cost)

        # PYR (векторно): доливка каждые P*ATR от последней цены, до N
        if ddir == 1:
            runmax = np.maximum.accumulate(seg_hi)
            maxgain = float(runmax[-1]) - entry_px
        else:
            runmin = np.minimum.accumulate(seg_lo)
            maxgain = entry_px - float(runmin[-1])
        for P in PYRS:
            full = int(maxgain // (P * atr0)) if maxgain > 0 else 0
            for N in PYR_MAX:
                nadd = min(N, full)
                # цены доливок: entry ± k*P*atr0, k=1..nadd
                pnl = 0.0
                for k in range(nadd + 1):
                    epx_k = entry_px + k * P * atr0 if ddir == 1 else entry_px - k * P * atr0
                    pnl += (cl[end_idx] - epx_k) * ddir / p - comm
                res[f'pyr_{P}_{N}'].append(pnl * cost)
    return res

def main():
    start, end = '2019-01-01', '2026-12-31'
    X, entry, L, rat, atr_n = 70, 'both', 5, 4.0, 14
    confs = ['base'] + [f'trail_{a}_{t}' for t in TRAILS for a in ACTS] + \
            [f'pyr_{pct}_{m}' for pct in PYRS for m in PYR_MAX]
    agg = {c: [] for c in confs}
    per_pair = {c: {} for c in confs}
    for tk in PAIRS:
        print(f'load {tk}', flush=True)
        bars = load_ticker_bars(tk, start, end)
        r = run_pair(tk, bars, X, entry, L, rat, atr_n)
        if not r: continue
        for c in confs:
            agg[c].extend(r[c])
            per_pair[c][tk] = float(np.mean(r[c])) if r[c] else np.nan
        print(f'  {tk}: base={len(r["base"])} trail1={len(r["trail_1.0_1.5"])} pyr1={len(r["pyr_1.0_2"])}', flush=True)
    out = {'period': f'{start}..{end}', 'pairs': PAIRS, 'configs': {}}
    for c in confs:
        v = np.array(agg[c], dtype=float)
        if len(v) == 0: out['configs'][c] = {'n': 0}; continue
        n = len(v); mean = float(v.mean()); wr = float((v > 0).mean())
        ec = np.cumsum(v); mdd = float((np.maximum.accumulate(ec) - ec).max())
        cross = int((np.array([per_pair[c][p] for p in PAIRS if p in per_pair[c]]) > 0).sum())
        t_pairs = tstat(np.array([per_pair[c][p] for p in PAIRS if p in per_pair[c]]))
        out['configs'][c] = {'n': n, 'mean_usd': round(mean, 2), 'wr': round(wr, 4),
                             'sum_usd': round(float(v.sum()), 0), 'mdd_usd': round(mdd, 0),
                             'cross': cross, 't_pairs': round(t_pairs, 2),
                             'by_pair': {p: round(per_pair[c][p], 2) for p in PAIRS}}
    with open('/home/user/projects/tqa-f/research/h6-fibretr/ampl_vect.json', 'w') as fp:
        import json; json.dump(out, fp, indent=1)
    print('=== AMPLIFIERS (VECTORIZED) ===', flush=True)
    for c in confs:
        d = out['configs'][c]
        if d.get('n', 0) == 0: print(c, 'empty'); continue
        print(f"{c:12s} n={d['n']:>7d} mean=${d['mean_usd']:>9.2f} sum=${d['sum_usd']:>14,.0f} "
              f"mdd=${d['mdd_usd']:>11,.0f} wr={d['wr']:.3f} cross={d['cross']}/9", flush=True)
    print('DONE', flush=True)

if __name__ == '__main__':
    main()