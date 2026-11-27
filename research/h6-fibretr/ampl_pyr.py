#!/usr/bin/env python3
"""СИСТЕМНЫЙ свип пирамидинга для h6-fibretr: base+доливки как ЕДИНАЯ позиция
(общий end_idx). Генерация доливок параметрическая, свип:
    step_atr  ∈ [0.25, 0.50, 1.00]  доля ATR между уровнями
    n_levels  ∈ [1, 2, 3]           макс. число доливок
    add_scale ∈ [0.5, 1.0]          вес доливки относительно базовой позиции
Для каждого combo считаем flat(pyr=нет) и pyr → net/peak/mdd в % ст.капитала.
Base детектится ОДИН раз, pyr-кривые строятся для всех combo (быстро).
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
OUTDIR = HERE + '/ampl_pyr'
STEPS   = [0.25, 0.50, 1.00]
NLVLS   = [1, 2, 3]
ADDS    = [0.5, 1.0]
GVALS   = [0.10, 0.30, 0.60]

def run_mode(S,E,D,EP,BU,notional,cl,n,leverage,p):
    eq,mdd_abs,mdd_pct,net = AB.build_curve(S,E,D,EP,BU,notional,cl,n,leverage,p)
    po = AB.max_open_rub(S,E,notional.astype(float),n)
    return {'net':net,'mdd':mdd_pct,'peak_open_rub':po}

def gen_pyr(base, bars, p, spread_pts, spread_pct, swap_l, swap_s, step_atr, n_levels):
    """Доливки: (in_i, end_i, ddir, epx, bu) для уровней k=1..n_levels кратных step_atr*atr0."""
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

def ev_array(events):
    S=[];E=[];D=[];EP=[];BU=[]
    for ev in events:
        S.append(int(ev[0]));E.append(int(ev[1]));D.append(int(ev[2]))
        EP.append(float(ev[3]));BU.append(float(ev[4]))
    return (np.array(S,dtype='int64'),np.array(E,dtype='int64'),np.array(D,dtype='float64'),
            np.array(EP,dtype='float64'),np.array(BU,dtype='float64'))

def analyze(tk,bars,spec):
    p=spec['point']; lev=spec.get('leverage'); leverage=40.0
    if isinstance(lev,str) and ':' in lev:
        try: leverage=float(lev.split(':')[1])
        except: pass
    elif isinstance(lev,(int,float)) and lev: leverage=float(lev)
    cl=np.array([b['prc'] for b in bars],dtype='float64'); n=len(cl)
    s=AB.detect_events(bars,p,spec.get('spread_pts'),spec.get('spread_pct'),
                       spec.get('swap_l') or 0.0, spec.get('swap_s') or 0.0)
    base=s['base']
    if not base: return None
    Sb,Eb,Db,EPb,BUb=ev_array(base)
    base_mode=run_mode(Sb,Eb,Db,EPb,BUb,np.full(len(Sb),40.0*BASE_CAP),cl,n,leverage,p)
    combos=[]
    for step,nlv,add in itertools.product(STEPS,NLVLS,ADDS):
        pyr=gen_pyr(base,bars,p,spec.get('spread_pts'),spec.get('spread_pct'),
                    spec.get('swap_l') or 0.0, spec.get('swap_s') or 0.0, step,nlv)
        if pyr:
            Sp,Ep,Dp,EPp,BUp=ev_array(pyr)
            S=np.concatenate([Sb,Sp]);E=np.concatenate([Eb,Ep]);D=np.concatenate([Db,Dp])
            EP=np.concatenate([EPb,EPp]);BU=np.concatenate([BUb,BUp])
            notional=np.concatenate([np.full(len(Sb),1.0),np.full(len(Sp),add)])
        else:
            S,E,D,EP,BU=Sb,Eb,Db,EPb,BUb
            notional=np.ones(len(Sb))
        for g in GVALS:
            pyr_m=run_mode(S,E,D,EP,BU,notional.astype(float)*g*BASE_CAP,cl,n,leverage,p)
            flat_m=run_mode(Sb,Eb,Db,EPb,BUb,np.full(len(Sb),g*BASE_CAP),cl,n,leverage,p)
            combos.append({'step_atr':step,'n_levels':nlv,'add_scale':add,'g':g,
                           'flat':flat_m,'pyr':pyr_m,
                           'd_net':pyr_m['net']-flat_m['net'],
                           'd_peak':pyr_m['peak_open_rub']-flat_m['peak_open_rub'],
                           'd_mdd':pyr_m['mdd']-flat_m['mdd']})
    return {'pair':tk,'n_base':len(Sb),'leverage':leverage,'base':base_mode,'combos':combos}

def main():
    specs=json.load(open(SPECFILE))
    fx={k:v for k,v in specs.items() if v.get('type')=='fx'}
    existing=[f.replace('.json','') for f in os.listdir(HERE+'/ampl_data') if f.endswith('.json')]
    fx={k:v for k,v in fx.items() if k in existing}
    os.makedirs(OUTDIR,exist_ok=True)
    print(f"pairs={len(fx)} combos={len(STEPS)*len(NLVLS)*len(ADDS)*len(GVALS)}",flush=True)
    done=0
    for tk,spec in fx.items():
        t0=time.time()
        try: bars=load_ticker_bars(tk,'2023-01-01','2026-12-31')
        except Exception as ex: print(f'[{tk}] ERR {ex}',flush=True); continue
        if not bars: print(f'[{tk}] nodata',flush=True); continue
        p=spec.get('point'); cp=SPECS_CANON[tk][1] if tk in SPECS_CANON else None
        if cp is not None: p=cp
        elif not p:
            cl_=np.array([b['prc'] for b in bars],dtype='float64'); d_=np.abs(np.diff(cl_)); d_=d_[d_>0]
            p=float(np.min(d_)) if len(d_) else 0.0001
        spec=dict(spec); spec['point']=p
        r=analyze(tk,bars,spec)
        if r is None: print(f'[{tk}] noevt',flush=True); continue
        with open(f'{OUTDIR}/{tk}.json','w') as fo: json.dump(r,fo,ensure_ascii=False)
        done+=1
        print(f'[{tk}] {done}/{len(fx)} t={time.time()-t0:.0f}s n_base={r["n_base"]}',flush=True)
    print('PYR_SWEEP_DONE',flush=True)

if __name__=='__main__': main()
