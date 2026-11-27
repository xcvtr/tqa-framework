#!/usr/bin/env python3
"""СИСТЕМНЫЙ свип КОМБО pyr×comp для h6-fibretr.
Цель — высокая эффективность трейдинга по времени: максимум ROI (net/капитал, % за период)
при жёстком DD<=20%, даёт ли связка pyr(доливки, един.позиция) + comp(реинвест from equity).

pyr события: (j, end_i, ddir, epx, bu), вес add относительно base (единая end_idx).
comp: notional[i] = weight_i * g * eq[Sr[i]-1]  (итеративная сходимость, как AB.metrics comp).
Свип: pyr из рабочей зоны (step_atr 0.25, nlv 1-2, add 0.5-1.0) × comp_g {0.05..0.30}.
Сравнение честное по eff=net/peak_open (нормализация на риск) и по ROI при DD<=20%.
"""
import sys, json, os, time, itertools
import numpy as np

HERE = '/home/user/projects/tqa-f/research/h6-fibretr'
sys.path.insert(0, '/home/user/projects/tqa-f')
sys.path.insert(0, HERE)
from tqa_f.data.forex_specs import SPECS as SPECS_CANON
from strategies.trend_sma.data_provider import load_ticker_bars

import ampl_boost as AB

BASE_CAP = 250_000.0
SPECFILE = HERE + '/alfaspecs/ALFA_parsed.json'
OUTDIR = HERE + '/ampl_comp_pyr'
STEPS   = [0.25]
NLVLS   = [1, 2]
ADDS    = [0.5, 1.0]
COMP_G  = [0.05, 0.10, 0.15, 0.20, 0.30]
DD_LIMIT = 20.0


def build_curve_comp(S, E, D, EP, BU, weight, cl, n, leverage, g):
    """Компаунд c весами: notional[i] = weight[i]*g*eq[Sr[i]-1] (итеративно)."""
    order = np.argsort(S, kind='stable')
    Sr, Er, Dr, EPr, BUr, wr = S[order], E[order], D[order], EP[order], BU[order], weight[order]
    notional = np.full(len(Sr), g * BASE_CAP)
    for it in range(15):
        eq, mdd_abs, mdd_pct, net = AB.build_curve(Sr, Er, Dr, EPr, BUr, notional, cl, n, leverage, 1.0)
        eq_at_in = eq[np.clip(Sr - 1, 0, n - 1)]
        new_notional = wr * g * eq_at_in
        if it and np.allclose(new_notional / np.maximum(1.0, notional), 1.0, atol=1e-4):
            notional = new_notional; break
        notional = new_notional
    eq, mdd_abs, mdd_pct, net = AB.build_curve(Sr, Er, Dr, EPr, BUr, notional, cl, n, leverage, 1.0)
    po = AB.max_open_rub(Sr, Er, notional, n)
    return net, mdd_pct, po, notional


def gen_pyr(base, bars, p, spread_pts, spread_pct, swap_l, swap_s, step_atr, n_levels):
    hi = np.array([b['hi'] for b in bars], dtype='float64')
    lo = np.array([b['lo'] for b in bars], dtype='float64')
    cl = np.array([b['prc'] for b in bars], dtype='float64')
    dates = np.array([b['ts'].date().toordinal() for b in bars], dtype='int64')
    atr = AB.atr_series(bars, AB.ATR_N)
    out = []
    for (bar_in, end_idx, ddir, entry_px, _, nights) in base:
        if end_idx <= bar_in: continue
        atr0 = float(atr[bar_in]) if bar_in < len(atr) else 0.0
        if not np.isfinite(atr0) or atr0 <= 0: atr0 = 0.0001
        end_px = cl[end_idx]
        spread = (entry_px*(spread_pct/100.0)/p) if spread_pct is not None else spread_pts
        swap_px = swap_l if ddir==1 else swap_s
        for k in range(1, n_levels+1):
            epx_k = entry_px + k*step_atr*atr0 if ddir==1 else entry_px - k*step_atr*atr0
            if ddir==1:
                hit = np.nonzero(hi[bar_in+1:end_idx+1] >= epx_k)[0]
            else:
                hit = np.nonzero(lo[bar_in+1:end_idx+1] <= epx_k)[0]
            if hit.size==0: continue
            j = bar_in+1+int(hit[0])
            if j >= end_idx: continue
            nj = int(dates[end_idx]-dates[j])
            bu = (end_px-epx_k)*ddir/p - spread + swap_px*nj
            out.append((j, end_idx, ddir, epx_k, bu))
    return out


def analyze(tk, bars, spec):
    p = spec['point']; lev = spec.get('leverage'); leverage = 40.0
    if isinstance(lev, str) and ':' in lev:
        try: leverage = float(lev.split(':')[1])
        except: pass
    elif isinstance(lev, (int, float)) and lev:
        leverage = float(lev)
    cl = np.array([b['prc'] for b in bars], dtype='float64'); n = len(cl)
    s = AB.detect_events(bars, p, spec.get('spread_pts'), spec.get('spread_pct'),
                         spec.get('swap_l') or 0.0, spec.get('swap_s') or 0.0)
    base = s['base']
    if not base: return None
    Sb = np.array([e[0] for e in base], dtype='int64'); Eb = np.array([e[1] for e in base], dtype='int64')
    Db = np.array([e[2] for e in base], dtype='float64'); EPb = np.array([e[3] for e in base], dtype='float64')
    BUb = np.array([e[4] for e in base], dtype='float64')
    combos = []
    for step, nlv, add, cg in itertools.product(STEPS, NLVLS, ADDS, COMP_G):
        pyr = gen_pyr(base, bars, p, spec.get('spread_pts'), spec.get('spread_pct'),
                      spec.get('swap_l') or 0.0, spec.get('swap_s') or 0.0, step, nlv)
        if pyr:
            Sp = np.array([e[0] for e in pyr], dtype='int64'); Ep = np.array([e[1] for e in pyr], dtype='int64')
            Dp = np.array([e[2] for e in pyr], dtype='float64'); EPp = np.array([e[3] for e in pyr], dtype='float64')
            BUp = np.array([e[4] for e in pyr], dtype='float64')
            S = np.concatenate([Sb, Sp]); E = np.concatenate([Eb, Ep]); D = np.concatenate([Db, Dp])
            EP = np.concatenate([EPb, EPp]); BU = np.concatenate([BUb, BUp])
            weight = np.concatenate([np.full(len(Sb), 1.0), np.full(len(Sp), add)])
        else:
            S, E, D, EP, BU = Sb, Eb, Db, EPb, BUb
            weight = np.ones(len(Sb))
        # comp (реинвест)
        cnet, cmdd, cpo, cnot = build_curve_comp(S, E, D, EP, BU, weight, cl, n, leverage, cg)
        ceff = cnet / cpo if cpo > 0 else 0
        # flat base при том же cg (реинвест без pyr, вес 1)
        fnet, fmdd, fpo, fnot = build_curve_comp(Sb, Eb, Db, EPb, BUb, np.ones(len(Sb)), cl, n, leverage, cg)
        feff = fnet / fpo if fpo > 0 else 0
        # флаги пропуска по DD-гейту
        combos.append({
            'comp_g': cg, 'step_atr': step, 'n_levels': nlv, 'add_scale': add,
            'comp': {'net': cnet, 'mdd': cmdd, 'peak': cpo, 'eff': ceff},
            'flatcomp': {'net': fnet, 'mdd': fmdd, 'peak': fpo, 'eff': feff},
            'd_eff': ceff - feff, 'd_net': cnet - fnet,
            'ok_dd': cmdd <= DD_LIMIT, 'ok_dd_flat': fmdd <= DD_LIMIT,
        })
    return {'pair': tk, 'n_base': len(Sb), 'leverage': leverage, 'combos': combos}


def main():
    specs = json.load(open(SPECFILE))
    fx = {k: v for k, v in specs.items() if v.get('type') == 'fx'}
    existing = [f.replace('.json','') for f in os.listdir(HERE+'/ampl_data') if f.endswith('.json')]
    fx = {k: v for k, v in fx.items() if k in existing}
    os.makedirs(OUTDIR, exist_ok=True)
    print(f"pairs={len(fx)} combos={len(STEPS)*len(NLVLS)*len(ADDS)*len(COMP_G)}", flush=True)
    done = 0
    for tk, spec in fx.items():
        t0 = time.time()
        try: bars = load_ticker_bars(tk, '2023-01-01', '2026-12-31')
        except Exception as ex: print(f'[{tk}] ERR {ex}', flush=True); continue
        if not bars: print(f'[{tk}] nodata', flush=True); continue
        p = spec.get('point'); cp = SPECS_CANON[tk][1] if tk in SPECS_CANON else None
        if cp is not None: p = cp
        elif not p:
            cl_ = np.array([b['prc'] for b in bars], dtype='float64'); d_ = np.abs(np.diff(cl_)); d_ = d_[d_>0]
            p = float(np.min(d_)) if len(d_) else 0.0001
        spec = dict(spec); spec['point'] = p
        r = analyze(tk, bars, spec)
        if r is None: print(f'[{tk}] noevt', flush=True); continue
        with open(f'{OUTDIR}/{tk}.json', 'w') as fo: json.dump(r, fo, ensure_ascii=False)
        done += 1
        print(f'[{tk}] {done}/{len(fx)} t={time.time()-t0:.0f}s n_base={r["n_base"]}', flush=True)
    print('COMPPYR_SWEEP_DONE', flush=True)


if __name__ == '__main__':
    main()