#!/usr/bin/env python3
"""Усилители h6-fibretr на FX, честная MTM-модель, старт CAP=250К.
Свип силы компаунда g для все 41 FX пар
"""
import sys, json, os, time
import numpy as np

sys.path.insert(0, '/home/user/projects/tqa-f')
from tqa_f.data.forex_specs import SPECS as SPECS_CANON
from strategies.trend_sma.data_provider import load_ticker_bars
from strategies.fibretr.detect import detect, atr_series

X, ENTRY, L, RAT, ATR_N = 70, 'both', 5, 4.0, 14
BASE_CAP = 250_000.0
MDD_TARGET = 15.0
SPECFILE = '/home/user/projects/tqa-f/research/h6-fibretr/alfaspecs/ALFA_parsed.json'
OUTDIR = '/home/user/projects/tqa-f/research/h6-fibretr/ampl_boost_sw'
G_VALUES = [0.03, 0.06, 0.10, 0.15, 0.20, 0.25, 0.30, 0.40, 0.60]

def _utc(s):
    return s.replace(tzinfo=__import__('datetime').timezone.utc)


# ---------- детект событий (base/trail/pyr) + своп ----------
def detect_events(bars, p, spread_pts, spread_pct, swap_l, swap_s):
    """events: list[ (bar_in, exit_i, ddir, entry_px, bu_pts, nights) ] bu_pts уже включает своп."""
    events = detect(bars, {'X': X, 'entry': ENTRY, 'L': L, 'rat': RAT, 'atr_n': ATR_N})
    ts = np.array([int(b['ts'].timestamp()) for b in bars], dtype='int64')
    hi = np.array([b['hi'] for b in bars], dtype='float64')
    lo = np.array([b['lo'] for b in bars], dtype='float64')
    cl = np.array([b['prc'] for b in bars], dtype='float64')
    n = len(cl)
    atr = atr_series(bars, ATR_N)
    dates = np.array([b['ts'].date().toordinal() for b in bars], dtype='int64')
    out = {'base': [], 'trail': [], 'pyr': []}
    for e in events:
        t = int(e['idx_impulse'])
        if t < 0 or t >= n - 1:
            continue
        ddir = 1 if e['direction'] == 'LONG' else -1
        hh, ll = float(e['hh']), float(e['ll'])
        if not (np.isfinite(hh) and np.isfinite(ll)) or hh <= ll:
            continue
        end_idx = int(np.searchsorted(ts, int(_utc(e['sess_end_ts']).timestamp()), side='left')) - 1
        if end_idx <= t:
            continue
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
        if not (lim_ok or bo_ok):
            continue
        pos = lim_pos if lim_ok else bo_pos
        entry_px = lvl if lim_ok else (hh if ddir == 1 else ll)
        bar_in = t + 1 + pos
        atr0 = float(atr[t])
        if not np.isfinite(atr0) or atr0 <= 0:
            atr0 = 0.0001
        end_px = cl[end_idx]
        spread = (entry_px * (spread_pct / 100.0) / p) if spread_pct is not None else spread_pts
        nights = int(dates[end_idx] - dates[bar_in])
        swap_px = swap_l if ddir == 1 else swap_s
        bu = ((end_px - entry_px) * ddir / p - spread) + swap_px * nights
        out['base'].append((bar_in, end_idx, ddir, entry_px, bu, nights))
        seg_i = bar_in + 1
        if seg_i > end_idx:
            seg_lo = np.empty(0); seg_hi = np.empty(0)
            out['trail'].append((bar_in, end_idx, ddir, entry_px, bu, nights))
        else:
            seg_lo = lo[seg_i:end_idx + 1]; seg_hi = hi[seg_i:end_idx + 1]
            px_out, exit_i = end_px, end_idx
            if ddir == 1:
                runmax = np.maximum.accumulate(seg_hi)
                act = runmax - entry_px >= 1.0 * atr0
                if act.any():
                    hit = act & (seg_lo <= runmax - 2.0 * atr0)
                    if hit.any():
                        i = int(np.argmax(hit)); px_out = runmax[i] - 2.0 * atr0; exit_i = seg_i + i
            else:
                runmin = np.minimum.accumulate(seg_lo)
                act = entry_px - runmin >= 1.0 * atr0
                if act.any():
                    hit = act & (seg_hi >= runmin + 2.0 * atr0)
                    if hit.any():
                        i = int(np.argmax(hit)); px_out = runmin[i] + 2.0 * atr0; exit_i = seg_i + i
            tn = int(dates[exit_i] - dates[bar_in])
            bu_t = (px_out - entry_px) * ddir / p - spread + swap_px * tn
            out['trail'].append((bar_in, exit_i, ddir, entry_px, bu_t, tn))
        if seg_hi.size:
            maxgain = (float(np.max(seg_hi)) - entry_px) if ddir == 1 else (entry_px - float(np.min(seg_lo)))
        else:
            maxgain = 0.0
        nadd = min(2, int(maxgain // (0.5 * atr0)) if maxgain > 0 else 0)
        for k in range(1, nadd + 1):
            epx_k = entry_px + k * 0.5 * atr0 if ddir == 1 else entry_px - k * 0.5 * atr0
            if ddir == 1:
                hitb = np.nonzero(hi[bar_in:end_idx + 1] >= epx_k)[0]
            else:
                hitb = np.nonzero(lo[bar_in:end_idx + 1] <= epx_k)[0]
            if hitb.size == 0:
                continue
            j = bar_in + int(hitb[0])
            if j >= end_idx:
                continue
            nj = int(dates[end_idx] - dates[j])
            bu_p = (end_px - epx_k) * ddir / p - spread + swap_px * nj
            out['pyr'].append((j, end_idx, ddir, epx_k, bu_p, nj))
    return out


# ---------- equity-кривая и метрики ----------
def build_curve(S, E, D, EP, BU, notional_rub, cl, n, leverage, p):
    """notional_rub[i] — руб-ноционал i-й позиции (все сделки).
    eq = BASE + cumsum(real) + cl*A - B, где real = notional*BU*p/EP."""
    real = np.zeros(n + 1); adiff = np.zeros(n + 1); bdiff = np.zeros(n + 1)
    np.add.at(real, E, notional_rub * BU * p / EP)
    np.add.at(adiff, S, notional_rub * D / EP); np.subtract.at(adiff, E, notional_rub * D / EP)
    np.add.at(bdiff, S, notional_rub * D); np.subtract.at(bdiff, E, notional_rub * D)
    real_c = np.cumsum(real)[:n]
    A = np.cumsum(adiff)[:n]; B = np.cumsum(bdiff)[:n]
    eq = BASE_CAP + real_c + cl * A - B
    peak = np.maximum.accumulate(eq)
    mdd_abs = float((peak - eq).max()) if n else 0.0
    mdd_pct = (mdd_abs / peak.max() * 100.0) if peak.max() > 0 else float('nan')
    net = float(eq[-1] - BASE_CAP)
    oc = np.zeros(n + 2); np.add.at(oc, S, notional_rub.astype(float)); np.subtract.at(oc, E + 1, notional_rub.astype(float))
    # peak_open в контрактах (ноционал/contract не нужен — в руб)
    return eq, mdd_abs, mdd_pct, net


def metrics(evs, cl, n, p, leverage, g, comp=False):
    """evs: events. g: fixed multiplier или frac equity. comp: компаунд."""
    if not evs:
        return None
    S = []; E = []; D = []; EP = []; BU = []
    for ev in evs:
        s, e, d, ep, bu = ev[0], ev[1], ev[2], ev[3], ev[4]
        s = int(s); e = int(e)
        if not (0 <= s < e < n - 1):
            continue
        S.append(s); E.append(e); D.append(int(d)); EP.append(float(ep)); BU.append(float(bu))
    if not S:
        return None
    S = np.array(S, dtype='int64'); E = np.array(E, dtype='int64')
    D = np.array(D, dtype='float64'); EP = np.array(EP, dtype='float64'); BU = np.array(BU, dtype='float64')
    n_ev = len(S)
    if not comp:
        notional = np.full(n_ev, g * BASE_CAP)
        eq, mdd_abs, mdd_pct, net = build_curve(S, E, D, EP, BU, notional, cl, n, leverage, p)
        S_, E_ = S, E
    else:
        # компаунд: notional_i = g * equity_до_входа(i). Итеративно от кривой прошлой итерации.
        order = np.argsort(S, kind='stable')
        Sr, Er, Dr, EPr, BUr = S[order], E[order], D[order], EP[order], BU[order]
        # equity_до входа = eq[Sr[i]-1] из финальной кривой. Итерации до сходимости.
        notional = np.full(n_ev, g * BASE_CAP)
        eq_prev = None
        for it in range(15):
            eq, mdd_abs, mdd_pct, net = build_curve(Sr, Er, Dr, EPr, BUr, notional, cl, n, leverage, p)
            eq_at_in = eq[np.clip(Sr - 1, 0, n - 1)]
            new_notional = g * eq_at_in
            if eq_prev is not None and np.allclose(new_notional / np.maximum(1.0, notional), 1.0, atol=1e-4):
                notional = new_notional; break
            notional = new_notional
            eq_prev = eq
        eq, mdd_abs, mdd_pct, net = build_curve(Sr, Er, Dr, EPr, BUr, notional, cl, n, leverage, p)
        S_, E_ = Sr, Er
    # peak открытого ноционала
    peak_open_rub = max_open_rub(S_, E_, notional, n)
    margin_pos = g * BASE_CAP / leverage if not comp else notional.mean() / leverage
    cap_rub = max(mdd_abs / (MDD_TARGET / 100.0), peak_open_rub / leverage)
    roi = net / cap_rub * 100.0 if cap_rub > 0 else float('nan')
    return {'n': n_ev, 'net': net, 'mdd_pct': mdd_pct, 'roi_pct': roi, 'capital_rub': cap_rub}


def max_open_rub(S, E, notional, n):
    """Суммарный открытый руб-ноционал в момент пика."""
    S = np.asarray(S); E = np.asarray(E); notional = np.asarray(notional)
    if len(S) == 0:
        return 0.0
    events = np.sort(np.concatenate([S, E + 1])).astype(int)
    # сканирование
    cur = 0.0; best = 0.0
    # строим дельты
    add = np.zeros(S.max() + 3 if len(S) else 3); rem = np.zeros_like(add)
    for s_, e_, nt in zip(S, E, notional):
        if 0 <= s_ < e_:
            add[min(s_, len(add) - 1)] += nt
            rem[min(e_ + 1, len(rem) - 1)] += nt
    for i in range(len(add)):
        cur += add[i]
        if i >= 1:
            cur -= rem[i - 1]
        if cur > best:
            best = cur
    return best


# ---------- главная функция свипа ----------
def sweep_comp(tk, bars, spec):
    p = spec['point']
    lev = spec.get('leverage')
    leverage = 40.0
    if isinstance(lev, str) and ':' in lev:
        try: leverage = float(lev.split(':')[1])
        except: pass
    elif isinstance(lev, (int, float)) and lev:
        leverage = float(lev)
    swap_l = spec.get('swap_l') or 0.0
    swap_s = spec.get('swap_s') or 0.0
    cl = np.array([b['prc'] for b in bars], dtype='float64')
    n = len(cl)
    s = detect_events(bars, p, spec.get('spread_pts'), spec.get('spread_pct'), swap_l, swap_s)
    
    # Get base metrics for comparison
    evs_base = s['base']
    base_metrics = None
    if evs_base:
        # Just run base metric calculation, we don't want to optimize g here for base
        base_metrics = metrics(evs_base, cl, n, p, leverage, 1.0, False)  # g=1.0 is arbitrary, we just want the metrics  
        # But let's read base results file if it exists to get accurate base numbers
        base_file = f'/home/user/projects/tqa-f/research/h6-fibretr/ampl_boost/{tk}.json'
        if os.path.exists(base_file):
            try:
                with open(base_file, 'r') as f:
                    base_result = json.load(f)
                    base_metrics = base_result['base'] 
            except Exception as e:
                print(f"Failed to load existing base data for {tk}: {e}")
    
    # Run metrics with fixed g values for the sweep
    grid_results = []
    
    for g in G_VALUES:
        evs = s['base']
        if evs:
            # Run comp metrics with fixed g value
            m = metrics(evs, cl, n, p, leverage, g, True)
            if m:
                m['g'] = g
                grid_results.append({
                    'g': g,
                    'roi': m['roi_pct'],
                    'mdd': m['mdd_pct'],
                    'net': m['net']
                })
    
    # Return results in the required format
    result = {
        'pair': tk,
        'n_base': len(evs_base),
        'base_roi': base_metrics['roi_pct'] if base_metrics else None,
        'base_mdd': base_metrics['mdd_pct'] if base_metrics else None,
        'grid': grid_results
    }
    
    return result


def main():
    specs = json.load(open(SPECFILE))
    fx = {k: v for k, v in specs.items() if v.get('type') == 'fx'}
    os.makedirs(OUTDIR, exist_ok=True)
    
    # Filter to just those that have base results already (41 files)
    existing_base_results = [f.replace('.json', '') for f in os.listdir('/home/user/projects/tqa-f/research/h6-fibretr/ampl_boost') if f.endswith('.json')]
    fx = {k: v for k, v in fx.items() if k in existing_base_results}
    
    print(f"Running sweep for {len(fx)} FX pairs")
    
    completed_pairs = 0
    
    for tk, spec in fx.items():
        t0 = time.time()
        p = spec.get('point')
        try:
            bars = load_ticker_bars(tk, '2023-01-01', '2026-12-31')
        except Exception as ex:
            print(f'[{tk}] ERR {ex}', flush=True)
            continue
            
        if not bars:
            print(f'[{tk}] nodata', flush=True)
            continue
            
        cp = SPECS_CANON[tk][1] if tk in SPECS_CANON else None
        if cp is not None:
            p = cp
        elif not p:
            cl = np.array([b['prc'] for b in bars], dtype='float64')
            d = np.abs(np.diff(cl)); d = d[d > 0]
            p = float(np.min(d)) if len(d) else 0.0001
            
        spec = dict(spec); spec['point'] = p
        
        r = sweep_comp(tk, bars, spec)
        
        # Save result to file
        with open(f'{OUTDIR}/{tk}.json', 'w') as fo:
            json.dump(r, fo, ensure_ascii=False)
            
        completed_pairs += 1
        print(f'[{tk}] processed. Completed {completed_pairs}/{len(fx)} pairs. t={time.time()-t0:.0f}s', flush=True)
        
    print('SWEEP_COMPLETED', flush=True)


if __name__ == '__main__':
    main()