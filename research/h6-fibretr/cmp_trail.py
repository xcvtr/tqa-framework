#!/usr/bin/env python3
"""Быстрое сравнение: ATR-trail (FX канон) vs %-trail (крипто-стиль) на eurusd."""
import sys, json, numpy as np
sys.path.insert(0,"/home/user/projects/tqa-f/research/h6-fibretr"); sys.path.insert(0,"/home/user/projects/tqa-f")
import ampl_boost as AB
from tqa_f.data.forex_specs import SPECS as SP
from strategies.trend_sma.data_provider import load_ticker_bars

spec=json.load(open("/home/user/projects/tqa-f/research/h6-fibretr/alfaspecs/ALFA_parsed.json"))["eurusd"]
cp=SP["eurusd"][1]; spec=dict(spec); spec["point"]=cp
bars=load_ticker_bars("eurusd","2023-01-01","2026-12-31")
s=AB.detect_events(bars,cp,spec.get("spread_pts"),spec.get("spread_pct"),spec.get("swap_l") or 0.0,spec.get("swap_s") or 0.0)
base=s["base"]
hi=np.array([b["hi"] for b in bars]); lo=np.array([b["lo"] for b in bars]); cl=np.array([b["prc"] for b in bars])
lev=40.0
spread=spec.get("spread_pts") or 0.0; swap_l=spec.get("swap_l") or 0.0; swap_s=spec.get("swap_s") or 0.0

def mod_exit(base, kind, a, d):
    dates=np.array([b["ts"].date().toordinal() for b in bars],dtype="int64")
    atr=AB.atr_series(bars,14)
    out=[]
    for (bi,ei,dd,entry,_,_) in base:
        px_out,exit_i=cl[ei],ei
        seg_i=bi+1
        if seg_i<=ei:
            a0=float(atr[bi]) if bi<len(atr) else 0
            if not np.isfinite(a0) or a0<=0: a0=cp  # fallback
            sg_hi=hi[seg_i:ei+1]; sg_lo=lo[seg_i:ei+1]
            if dd==1:
                runmax=np.maximum.accumulate(sg_hi)
                on=(runmax-entry)>= (a*a0 if kind=='atr' else a*abs(entry))
                if on.any():
                    trig=(sg_lo<=runmax-(d*a0)) if kind=='atr' else (sg_lo<=runmax*(1.0-d))
                    hit=on & trig
                    if hit.any():
                        i=int(np.argmax(hit))
                        px_out=runmax[i]-d*a0 if kind=='atr' else runmax[i]*(1.0-d)
                        exit_i=seg_i+i
            else:
                runmin=np.minimum.accumulate(sg_lo)
                on=(entry-runmin)>= (a*a0 if kind=='atr' else a*abs(entry))
                if on.any():
                    trig=(sg_hi>=runmin+d*a0) if kind=='atr' else (sg_hi>=runmin*(1.0+d))
                    hit=on & trig
                    if hit.any():
                        i=int(np.argmax(hit))
                        px_out=runmin[i]+d*a0 if kind=='atr' else runmin[i]*(1.0+d)
                        exit_i=seg_i+i
        tn=int(dates[exit_i]-dates[bi])
        bu=(px_out-entry)*dd/cp-spread+(swap_l if dd==1 else swap_s)*tn
        out.append((bi,exit_i,dd,entry,bu))
    return out

def run(ev):
    S=np.array([e[0] for e in ev]);E=np.array([e[1] for e in ev]);D=np.array([e[2] for e in ev])
    EP=np.array([e[3] for e in ev]);BU=np.array([e[4] for e in ev])
    _,_,mdd,net=AB.build_curve(S,E,D,EP,BU,np.full(len(S),0.30*250000),cl,len(cl),lev,cp)
    po=AB.max_open_rub(S,E,np.full(len(S),0.30*250000),len(cl))
    return net,mdd,po

notl=np.full(len(base),0.30*250000)
flatnet,flatmdd,flatpo=run(base)
feff=flatnet/flatpo if flatpo>0 else 0
print(f"flat:    net={flatnet:>10,.0f}  eff={feff:.4f}  peak={flatpo:,.0f}  mdd={flatmdd:.1f}%  n={len(base)}")
print("--- ATR-trail (FX, act/трейл в ATR) ---")
for (a,d) in [(0.25,0.5),(0.5,1.0),(1.0,2.0),(1.0,1.0)]:
    ev=mod_exit(base,'atr',a,d)
    net,mdd,po=run(ev); eff=net/po if po>0 else 0
    print(f"  act{a}/d{d}: net={net:>10,.0f}  eff={eff:.4f}(Δ{eff-feff:+.4f})  peak={po:,.0f}  mdd={mdd:.1f}%")
print("--- %-trail (крипто-стиль) ---")
for (a,d) in [(0.01,0.005),(0.02,0.01),(0.02,0.02),(0.03,0.015)]:
    ev=mod_exit(base,'pct',a,d)
    net,mdd,po=run(ev); eff=net/po if po>0 else 0
    print(f"  act{a}/d{d}: net={net:>10,.0f}  eff={eff:.4f}(Δ{eff-feff:+.4f})  peak={po:,.0f}  mdd={mdd:.1f}%")
