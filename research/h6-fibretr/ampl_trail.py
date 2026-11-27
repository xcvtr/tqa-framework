#!/usr/bin/env python3
"""СИСТЕМНЫЙ свип TRAILING SL для h6-fibretr.
Трейлинг = модификация ВЫХОДА: те же входы что base (entry на X% отката/пробоя),
но exit срезается трейлом (откат trail*atr0 от пика после активации на act*atr0
от входа). Если трейл не активировался/не сработал — выход на конец сессии (как base).
Сравнение trail vs flat(base) при ТОМ ЖЕ notional (N сделок * g*BASE_CAP) — поск.
это exit-модификация, а не добавление позиций, ноционал одинаковый, сравнение честное:
net/peak улучшение = настоящий Calmar-буст (трейл режет просадки).
Сетка: act_atr {0.25,0.5,1.0,1.5} × trail_atr {0.5,1.0,1.5,2.0,2.5,3.0} = 24 combo × g.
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
OUTDIR = HERE + '/ampl_trail'
ACTS   = [0.25, 0.50, 1.00, 1.50]
TRAILS = [0.50, 1.00, 1.50, 2.00, 2.50, 3.00]
GVALS  = [0.10, 0.30, 0.60]

def run_mode(S,E,D,EP,BU,notional,cl,n,leverage,p):
    eq,mdd_abs,mdd_pct,net = AB.build_curve(S,E,D,EP,BU,notional,cl,n,leverage,p)
    po = AB.max_open_rub(S,E,notional.astype(float),n)
    return {'net':net,'mdd':mdd_pct,'peak_open_rub':po}

def gen_trail(base, bars, p, spread_pts, spread_pct, swap_l, swap_s, act_atr, trail_atr):
    """Модифицирует ВЫХОД каждой base-сделки трейлом. Выдаёт события (in,out,ddir,entry,bu).
    act_atr: дистанция от входа для активации трейла; trail_atr: откат от пика для выхода."""
    hi = np.array([b['hi'] for b in bars], dtype='float64')
    lo = np.array([b['lo'] for b in bars], dtype='float64')
    cl = np.array([b['prc'] for b in bars], dtype='float64')
    dates = np.array([b['ts'].date().toordinal() for b in bars], dtype='int64')
    atr = AB.atr_series(bars, AB.ATR_N)
    out = []
    for (bar_in, end_idx, ddir, entry_px, _, _) in base:
        atr0 = float(atr[bar_in]) if bar_in < len(atr) else 0.0
        if not np.isfinite(atr0) or atr0 <= 0: atr0 = 0.0001
        seg_i = bar_in + 1
        if seg_i > end_idx:
            px_out, exit_i = cl[end_idx], end_idx
        else:
            seg_lo = lo[seg_i:end_idx+1]; seg_hi = hi[seg_i:end_idx+1]
            px_out, exit_i = cl[end_idx], end_idx
            if ddir == 1:
                runmax = np.maximum.accumulate(seg_hi)
                act = runmax - entry_px >= act_atr * atr0
                if act.any():
                    hit = act & (seg_lo <= runmax - trail_atr * atr0)
                    if hit.any():
                        i = int(np.argmax(hit)); px_out = runmax[i] - trail_atr*atr0; exit_i = seg_i + i
            else:
                runmin = np.minimum.accumulate(seg_lo)
                act = entry_px - runmin >= act_atr * atr0
                if act.any():
                    hit = act & (seg_hi >= runmin + trail_atr * atr0)
                    if hit.any():
                        i = int(np.argmax(hit)); px_out = runmin[i] + trail_atr*atr0; exit_i = seg_i + i
        end_px = cl[end_idx]
        spread = (entry_px*(spread_pct/100.0)/p) if spread_pct is not None else spread_pts
        swap_px = swap_l if ddir==1 else swap_s
        tn = int(dates[exit_i]-dates[bar_in])
        bu = (px_out-entry_px)*ddir/p - spread + swap_px*tn
        out.append((bar_in, exit_i, ddir, entry_px, bu))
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
    for act,trail in itertools.product(ACTS,TRAILS):
        tr=gen_trail(base,bars,p,spec.get('spread_pts'),spec.get('spread_pct'),
                     spec.get('swap_l') or 0.0, spec.get('swap_s') or 0.0, act,trail)
        St,Et,Dt,EPt,BUt=ev_array(tr)
        n_tr=len(St)
        # сколько трейлов реально сработало раньше конца сессии
        n_early=int(np.sum(Et<Eb))
        for g in GVALS:
            tr_m=run_mode(St,Et,Dt,EPt,BUt,np.full(n_tr,g*BASE_CAP),cl,n,leverage,p)
            flat_m=run_mode(Sb,Eb,Db,EPb,BUb,np.full(len(Sb),g*BASE_CAP),cl,n,leverage,p)
            combos.append({'act':act,'trail':trail,'g':g,'n_early':n_early,
                           'flat':flat_m,'trail_m':tr_m,
                           'd_net':tr_m['net']-flat_m['net'],
                           'd_peak':tr_m['peak_open_rub']-flat_m['peak_open_rub'],
                           'd_mdd':tr_m['mdd']-flat_m['mdd']})
    return {'pair':tk,'n_base':len(Sb),'leverage':leverage,'base':base_mode,'combos':combos}

def main():
    specs=json.load(open(SPECFILE))
    fx={k:v for k,v in specs.items() if v.get('type')=='fx'}
    existing=[f.replace('.json','') for f in os.listdir(HERE+'/ampl_data') if f.endswith('.json')]
    fx={k:v for k,v in fx.items() if k in existing}
    os.makedirs(OUTDIR,exist_ok=True)
    print(f"pairs={len(fx)} combos={len(ACTS)*len(TRAILS)*len(GVALS)}",flush=True)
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
    print('TRAIL_SWEEP_DONE',flush=True)

if __name__=='__main__': main()