#!/usr/bin/env python3
"""Честное сравнение компаунд vs flat при том же g для h6-fibretr (41 FX пары).
Разделяем доход (net) и риск (peak_open_rub, mdd). ROI_comp/ROI_flat не смещаем
делением на peak_open_rub компаунда: считаем и net-прирост, и риск отдельно.
"""
import sys, json, os, time
import numpy as np

sys.path.insert(0, '/home/user/projects/tqa-f')
from tqa_f.data.forex_specs import SPECS as SPECS_CANON
from strategies.trend_sma.data_provider import load_ticker_bars

import ampl_comp_sw as ACS   # переиспользуем detect_events, build_curve, max_open_rub, BASE_CAP

X, ENTRY, L, RAT, ATR_N = 70, 'both', 5, 4.0, 14
BASE_CAP = 250_000.0
MDD_TARGET = 15.0
SPECFILE = '/home/user/projects/tqa-f/research/h6-fibretr/alfaspecs/ALFA_parsed.json'
OUTDIR = '/home/user/projects/tqa-f/research/h6-fibretr/ampl_data'
G_VALUES = [0.03, 0.06, 0.10, 0.15, 0.20, 0.30, 0.50, 1.00, 2.00]

def run_mode(S, E, D, EP, BU, notional, cl, n, leverage, p):
    """Возвращает net, mdd_pct, peak_open_rub, aum_max(max equity)."""
    eq, mdd_abs, mdd_pct, net = ACS.build_curve(S, E, D, EP, BU, notional, cl, n, leverage, p)
    po = ACS.max_open_rub(S, E, notional.astype(float), n)
    aum_max = float(np.max(eq))
    return {'net': net, 'mdd': mdd_pct, 'peak_open_rub': po, 'aum_max': aum_max}

def comp_notional(S, E, D, EP, BU, cl, n, leverage, p, g, nmax_iter=15):
    order = np.argsort(S, kind='stable')
    Sr, Er, Dr, EPr, BUr = S[order], E[order], D[order], EP[order], BU[order]
    notional = np.full(len(Sr), g * BASE_CAP)
    eq_prev = None
    for _ in range(nmax_iter):
        eq, _, _, _ = ACS.build_curve(Sr, Er, Dr, EPr, BUr, notional, cl, n, leverage, p)
        eq_at_in = eq[np.clip(Sr - 1, 0, n - 1)]
        new_notional = g * eq_at_in
        if eq_prev is not None and np.allclose(new_notional / np.maximum(1.0, notional), 1.0, rtol=1e-4, atol=0):
            notional = new_notional; break
        notional = new_notional; eq_prev = eq
    return Sr, Er, Dr, EPr, BUr, notional

def prep(evs):
    S=[];E=[];D=[];EP=[];BU=[]
    for ev in evs:
        s,e,d,ep,bu = int(ev[0]),int(ev[1]),int(ev[2]),float(ev[3]),float(ev[4])
        S.append(s);E.append(e);D.append(d);EP.append(ep);BU.append(bu)
    return (np.array(S,dtype='int64'),np.array(E,dtype='int64'),np.array(D,dtype='float64'),
            np.array(EP,dtype='float64'),np.array(BU,dtype='float64'))

def analyze(tk, bars, spec):
    p = spec['point']
    lev = spec.get('leverage'); leverage = 40.0
    if isinstance(lev, str) and ':' in lev:
        try: leverage = float(lev.split(':')[1])
        except: pass
    elif isinstance(lev,(int,float)) and lev: leverage = float(lev)
    cl = np.array([b['prc'] for b in bars], dtype='float64'); n = len(cl)
    s = ACS.detect_events(bars, p, spec.get('spread_pts'), spec.get('spread_pct'),
                          spec.get('swap_l') or 0.0, spec.get('swap_s') or 0.0)
    evs = s['base']
    if not evs: return None
    S,E,D,EP,BU = prep(evs)
    # base = канон g=leverage (полное плечо)
    base = run_mode(S,E,D,EP,BU,np.full(len(S), leverage*BASE_CAP), cl, n, leverage, p)
    grid = []
    for g in G_VALUES:
        flat = run_mode(S,E,D,EP,BU,np.full(len(S), g*BASE_CAP), cl, n, leverage, p)
        Sr,Er,Dr,EPr,BUr,notional = comp_notional(S,E,D,EP,BU,cl,n,leverage,p,g)
        comp = run_mode(Sr,Er,Dr,EPr,BUr,notional, cl, n, leverage, p)
        grid.append({
            'g': g,
            'flat': flat, 'comp': comp,
            'd_net': comp['net'] - flat['net'],
            'd_peak': comp['peak_open_rub'] - flat['peak_open_rub'],
            'd_mdd': comp['mdd'] - flat['mdd'],
        })
    return {'pair': tk, 'n': len(evs), 'leverage': leverage,
            'base': base, 'grid': grid}

def main():
    specs = json.load(open(SPECFILE))
    fx = {k:v for k,v in specs.items() if v.get('type')=='fx'}
    existing = [f.replace('.json','') for f in os.listdir('/home/user/projects/tqa-f/research/h6-fibretr/ampl_boost') if f.endswith('.json')]
    fx = {k:v for k,v in fx.items() if k in existing}
    os.makedirs(OUTDIR, exist_ok=True)
    print(f"pairs={len(fx)}", flush=True)
    done=0
    for tk, spec in fx.items():
        t0=time.time()
        try: bars = load_ticker_bars(tk,'2023-01-01','2026-12-31')
        except Exception as ex:
            print(f'[{tk}] ERR {ex}', flush=True); continue
        if not bars:
            print(f'[{tk}] nodata', flush=True); continue
        p = spec.get('point')
        cp = SPECS_CANON[tk][1] if tk in SPECS_CANON else None
        if cp is not None: p = cp
        elif not p:
            cl_=np.array([b['prc'] for b in bars],dtype='float64')
            d_=np.abs(np.diff(cl_)); d_=d_[d_>0]
            p=float(np.min(d_)) if len(d_) else 0.0001
        spec=dict(spec); spec['point']=p
        r = analyze(tk, bars, spec)
        if r is None:
            print(f'[{tk}] noevt', flush=True); continue
        with open(f'{OUTDIR}/{tk}.json','w') as fo: json.dump(r, fo, ensure_ascii=False)
        done+=1
        print(f'[{tk}] {done}/{len(fx)} t={time.time()-t0:.0f}s', flush=True)
    print('COMP_ANALYZE_DONE', flush=True)

if __name__=='__main__':
    main()
