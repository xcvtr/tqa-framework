#!/usr/bin/env python3
"""H6-fibretr: действие усилителей ОТДЕЛЬНО (research).

База: X=70, entry=both, L=5, rat>=4, выход конец сессии (как в порте).
Эксперимент 1 (TRAIL): выход по трейлингу T*ATR от пика (после активации act*ATR),
    вместо конца сессии. Пирамидинга нет.
Эксперимент 2 (PYR):  доливки по P*ATR от последнего входа (в сторону), до N добавок,
    выход всех — конец сессии. Трейлинга нет.

Считаем PnL USD (1 лот на единицу позиции), MDD по реализованной кривой,
t и cross как в порте. Один проход по барам пары на все конфиги.

Usage:
    PYTHONPATH=. python3 research/h6-fibretr/ampl_test.py --start 2019-01-01 --end 2026-12-31
Output: research/h6-fibretr/ampl_result.json + печать сводки
"""
import argparse
import json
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
PAIRS = ['audusd', 'eurgbp', 'eurjpy', 'eurusd', 'gbpusd', 'usdcad', 'usdchf', 'usdjpy', 'xauusd']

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

TRAILS = [0.5, 1.0, 1.5, 2.0]
ACTS = [0.5, 1.0]
PYRS = [0.5, 1.0, 1.5]
PYR_MAX = [1, 2]

def run_pair(pair, bars, X, entry, L, rat, atr_n):
    """Возвращает per-config списки PnL USD (реализованного, лот=1/единицу)."""
    if not bars: return None
    events = detect(bars, {'X': X, 'entry': entry, 'L': L, 'rat': rat, 'atr_n': atr_n})
    if not events: return None
    ts = np.array([int(b['ts'].timestamp()) for b in bars], dtype='int64')
    hi = np.array([b['hi'] for b in bars], dtype='float64')
    lo = np.array([b['lo'] for b in bars], dtype='float64')
    cl = np.array([b['prc'] for b in bars], dtype='float64')
    op = np.array([b['opn'] for b in bars], dtype='float64')
    p = ps(pair); comm = COMMISSION.get(pair, 1.0)
    atr = np.array([b['atr'] for b in bars], dtype='float64') if 'atr' in bars[0] else None
    # ATR вычислим сами (SMA TR14) если нет в баре
    if atr is None:
        prev_c = np.concatenate([[cl[0]], cl[:-1]])
        tr = np.maximum(hi - lo, np.maximum(np.abs(hi - prev_c), np.abs(lo - prev_c)))
        atr = np.convolve(tr, np.ones(atr_n) / atr_n, mode='same')

    res = {f'trail_{a}_{t}': [] for t in TRAILS for a in ACTS}
    res.update({f'pyr_{p}_{m}': [] for p in PYRS for m in PYR_MAX})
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
        cost_at_entry = pip_cost_usd(pair, entry_px)
        atr0 = float(atr[t]) if np.isfinite(atr[t]) else float(atr[end_idx])
        if not np.isfinite(atr0) or atr0 <= 0: atr0 = 0.0001

        # --- BASE: конец сессии, 1 лот
        gross_pp = (cl[end_idx] - entry_px) * ddir / p - comm
        res['base'].append(gross_pp * cost_at_entry)

        # --- TRAIL: от pos+1, трейлинг T*ATR от пика после активации act*ATR
        for a in ACTS:
            for tT in TRAILS:
                px_out = None; i_out = end_idx
                best = entry_px
                if ddir == 1:
                    for i in range(pos + 1, end_idx + 1):
                        if hi[i] > best: best = hi[i]
                        if best - entry_px >= a * atr0:
                            if lo[i] <= best - tT * atr0:
                                px_out = best - tT * atr0; i_out = i; break
                else:
                    for i in range(pos + 1, end_idx + 1):
                        if lo[i] < best: best = lo[i]
                        if entry_px - best >= a * atr0:
                            if hi[i] >= best + tT * atr0:
                                px_out = best + tT * atr0; i_out = i; break
                if px_out is None: px_out = cl[end_idx]
                res[f'trail_{a}_{tT}'].append(((px_out - entry_px) * ddir / p - comm) * cost_at_entry)

        # --- PYR: доливки по P*ATR от последнего входа, до N добавок; выход конец сессии
        # PnL = (1 + nadd) лотов закрыты в конец сессии, но каждая добавка вошла дороже/дешевле
        for P in PYRS:
            for N in PYR_MAX:
                nadd = 0; last_ep = entry_px; add_px = []
                for i in range(pos + 1, end_idx + 1):
                    if nadd >= N: break
                    if ddir == 1:
                        if hi[i] - last_ep >= P * atr0:
                            last_ep += P * atr0; nadd += 1; add_px.append(last_ep)
                    else:
                        if last_ep - lo[i] >= P * atr0:
                            last_ep -= P * atr0; nadd += 1; add_px.append(last_ep)
                # закрытие всех позиций в конец сессии
                pnl_pp = 0.0
                for epx in [entry_px] + add_px:
                    pnl_pp += (cl[end_idx] - epx) * ddir / p - comm
                res[f'pyr_{P}_{N}'].append(pnl_pp * cost_at_entry)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--start', default='2019-01-01')
    ap.add_argument('--end', default='2026-12-31')
    ap.add_argument('--X', type=int, default=70)
    ap.add_argument('--entry', default='both')
    ap.add_argument('--L', type=int, default=5)
    ap.add_argument('--rat', type=float, default=4.0)
    ap.add_argument('--atr_n', type=int, default=14)
    args = ap.parse_args()

    confs = ['base'] + [f'trail_{a}_{t}' for t in TRAILS for a in ACTS] + \
            [f'pyr_{p}_{m}' for p in PYRS for m in PYR_MAX]
    agg = {c: [] for c in confs}
    per_pair = {c: {} for c in confs}

    for tk in PAIRS:
        print(f'load {tk}', flush=True)
        bars = load_ticker_bars(tk, args.start, args.end)
        r = run_pair(tk, bars, args.X, args.entry, args.L, args.rat, args.atr_n)
        if not r: continue
        for c in confs:
            agg[c].extend(r[c])
            per_pair[c][tk] = float(np.mean(r[c])) if r[c] else np.nan
        print(f'  {tk} bars={len(bars)} base={len(r["base"])}', flush=True)

    out = {'X': args.X, 'entry': args.entry, 'L': args.L, 'rat': args.rat,
           'period': f'{args.start}..{args.end}', 'pairs': PAIRS, 'configs': {}}
    for c in confs:
        v = np.array(agg[c], dtype=float)
        if len(v) == 0:
            out['configs'][c] = {'n': 0}; continue
        n = len(v); mean = float(v.mean()); wr = float((v > 0).mean())
        ec = np.cumsum(v)
        mdd = float((np.maximum.accumulate(ec) - ec).max())
        cross = int((np.array([per_pair[c][p] for p in PAIRS if p in per_pair[c]]) > 0).sum())
        t = tstat(np.array([per_pair[c][p] for p in PAIRS if p in per_pair[c] and not np.isnan(per_pair[c][p])]))
        out['configs'][c] = {'n': n, 'mean_usd': round(mean, 2), 'wr': round(wr, 4),
                             'sum_usd': round(float(v.sum()), 0), 'mdd_usd': round(mdd, 0),
                             'cross': cross, 't_pairs': round(t, 2),
                             'by_pair': {p: round(per_pair[c][p], 2) for p in PAIRS}}
    with open('/home/user/projects/tqa-f/research/h6-fibretr/ampl_result.json', 'w') as f:
        json.dump(out, f, indent=1)
    print('=== AMPLIFIERS SUMMARY ===', flush=True)
    for c in confs:
        d = out['configs'][c]
        if d.get('n', 0) == 0: print(c, 'empty'); continue
        print(f"{c:12s} n={d['n']:>7d} mean=${d['mean_usd']:>9.2f} sum=${d['sum_usd']:>14,.0f} "
              f"mdd=${d['mdd_usd']:>11,.0f} wr={d['wr']:.3f} cross={d['cross']}/9", flush=True)
    print('DONE', flush=True)

if __name__ == '__main__':
    main()
