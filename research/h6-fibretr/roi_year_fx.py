#!/usr/bin/env python3
"""ROI base по годам (2025 IS / 2026 OOS) для FX пары, режем события по году входа."""
import sys, json, glob, os
import numpy as np
sys.path.insert(0, '/home/user/projects/tqa-f')
from tqa_f.data.forex_specs import SPECS as SPECS_CANON
from strategies.trend_sma.data_provider import load_ticker_bars
from strategies.fibretr.detect import detect, atr_series

X, ENTRY, L, RAT, ATR_N = 70, 'both', 5, 4.0, 14
BASE_RUB = 50_000.0
MDD_TARGET = 15.0
SPECFILE = '/home/user/projects/tqa-f/research/h6-fibretr/alfaspecs/ALFA_parsed.json'
specs = json.load(open(SPECFILE))

def detect_events_base(bars, p, spread_pts, spread_pct, s_ts, e_ts):
    events = detect(bars, {'X': X, 'entry': ENTRY, 'L': L, 'rat': RAT, 'atr_n': ATR_N})
    ts = np.array([int(b['ts'].timestamp()) for b in bars], dtype='int64')
    t0 = int(np.datetime64(s_ts).astype('datetime64[s]').astype(np.int64))
    t1 = int(np.datetime64(e_ts).astype('datetime64[s]').astype(np.int64))
    hi = np.array([b['hi'] for b in bars], dtype='float64')
    lo = np.array([b['lo'] for b in bars], dtype='float64')
    cl = np.array([b['prc'] for b in bars], dtype='float64')
    n = len(cl)
    atr = atr_series(bars, ATR_N)
    out = []
    for e in events:
        t = int(e['idx_impulse'])
        if t < 0 or t >= n - 1:
            continue
        ddir = 1 if e['direction'] == 'LONG' else -1
        hh, ll = float(e['hh']), float(e['ll'])
        if not (np.isfinite(hh) and np.isfinite(ll)) or hh <= ll:
            continue
        end_idx = int(np.searchsorted(ts, int(np.datetime64(e['sess_end_ts']).astype('datetime64[s]').astype(np.int64)), side='left')) - 1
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
        # фильтр по году входа
        tin = ts[bar_in]
        if tin < t0 or tin > t1:
            continue
        atr0 = float(atr[t]) if t < len(atr) else np.nan
        if not np.isfinite(atr0) or atr0 <= 0: atr0 = 0.0001
        end_px = cl[end_idx]
        spread = (entry_px * (spread_pct / 100.0) / p) if spread_pct is not None else spread_pts
        bu = ((end_px - entry_px) * ddir / p - spread)
        out.append((bar_in, end_idx, ddir, entry_px, bu))
    return out, ts, cl

def metrics_year(evs, cl, n, p, g):
    S=[];E=[];D=[];EP=[];BU=[]
    for (s,e,d,ep,bu) in evs:
        s=int(s);e=int(e)
        if 0<=s<e<n-1:
            S.append(s);E.append(e);D.append(int(d));EP.append(float(ep));BU.append(float(bu))
    if not S: return 0.0, 0.0
    S=np.array(S,dtype='int64');E=np.array(E,dtype='int64')
    D=np.array(D,dtype='float64');EP=np.array(EP,dtype='float64');BU=np.array(BU,dtype='float64')
    const=g*BASE_RUB
    real=np.zeros(n+1);adiff=np.zeros(n+1);bdiff=np.zeros(n+1)
    np.add.at(real,E,const*BU*p/EP)
    np.add.at(adiff,S,const*D/EP);np.subtract.at(adiff,E,const*D/EP)
    np.add.at(bdiff,S,const*D);np.subtract.at(bdiff,E,const*D)
    real_c=np.cumsum(real)[:n];A=np.cumsum(adiff)[:n];B=np.cumsum(bdiff)[:n]
    eq=BASE_RUB+real_c+cl*A-B
    net=float(eq[-1]-BASE_RUB)
    oc=np.zeros(n+2);np.add.at(oc,S,1);np.subtract.at(oc,E+1,1)
    peak_open=float(np.cumsum(oc).max()) if n else 0.0
    margin_pos=const/40.0
    capital=max((float((np.maximum.accumulate(eq)-eq).max())/(MDD_TARGET/100.0)), peak_open*margin_pos)
    return net, capital

def main():
    spec_global = json.load(open(SPECFILE))
    fx = [k for k,v in spec_global.items() if v.get('type')=='fx']
    res={}
    for tk in fx:
        spec = spec_global.get(tk, {})
        canon_p = SPECS_CANON[tk][1] if tk in SPECS_CANON else None
        try:
            bars=load_ticker_bars(tk, '2023-01-01', '2026-12-31')
        except Exception as ex:
            res[tk]={'err':str(ex)}; print(f'[{tk}] ERR {ex}',flush=True); continue
        if not bars:
            res[tk]={'err':'no bars'}; print(f'[{tk}] no bars',flush=True); continue
        p=float(canon_p if canon_p is not None else spec.get('point') or 1.0)
        spread_pts=spec.get('spread_pts'); spread_pct=spec.get('spread_pct')
        # g из полного прогона (ptrades5)
        gout=glob.glob(f'/home/user/projects/tqa-f/research/h6-fibretr/ptrades5/{tk}.json')
        g=40.0
        if gout:
            d=json.load(open(gout[0])).get('base')
            if d: g=float(d.get('g_opt',40.0))
        row={}
        # детект один раз, режем события по году входа
        evs,ts,cl = detect_events_base(bars,p,spread_pts,spread_pct,'1900-01-01','2100-01-01')
        for yr in (2025,2026):
            t0 = int(np.datetime64(f'{yr}-01-01').astype('datetime64[s]').astype(np.int64))
            t1 = int(np.datetime64(f'{yr}-12-31 23:59').astype('datetime64[s]').astype(np.int64))
            yev = [e for e in evs if t0 <= ts[e[0]] <= t1]
            net,cap = metrics_year(yev,cl,len(cl),p,g)
            row[yr]={'n':len(yev),'net_rub':round(net),'cap_rub':round(cap),
                     'roi_pct':round(net/cap*100,2) if cap>0 else None}
        res[tk]=row
        b=row[2025];o=row[2026]
        print(f'[{tk}] g={g:.0f} | 2025 n={b["n"]} net={b["net_rub"]:,.0f} ROI={b["roi_pct"]:.1f}% | 2026 n={o["n"]} net={o["net_rub"]:,.0f} ROI={o["roi_pct"]:.1f}%',flush=True)
    out='/home/user/projects/tqa-f/research/h6-fibretr/roi_year_fx.json'
    json.dump(res,open(out,'w'),ensure_ascii=False,indent=1)
    print('WROTE',out,'pairs:',len(res))

if __name__=='__main__':
    main()
