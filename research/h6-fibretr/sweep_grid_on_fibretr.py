#!/usr/bin/env python3
"""Грид-на-фибретровских-импульсах (M1, detect.py из проверенной fibretr).

Идея (по указанию: взять таймфрейм M1 и код детекта из fibretr, применить в
грид для ловли откатов): грид остаётся контр-трендом — ловит откат ПОСЛЕ
импульса. Но импульсы теперь детектит фибретровский detect() на M1 (окно
L=2..5, rat>=4, с фильтром сессий), а не гридовский M15-свинг.

Исполнение на M1:
  LONG-импульс (move вверх, пик=hh): грид SHORT — лимитка lev=hh-rr*move,
    стоп=lev+sa*ATR, тейк=lev-dep*move. Вход c t+1 (каузально).
  SHORT-импульс: наоборот LONG.
Выход: конец сессии по close (как fibretr) либо стоп/тейк раньше.
"""
import sys, os, time, json, csv
import numpy as np
import pandas as pd
from datetime import datetime, timezone

sys.path.insert(0, '/home/user/projects/tqa-f')
from strategies.trend_sma.data_provider import load_ticker_bars
from strategies.fibretr.detect import detect, session_of, session_end, _to_dt
from strategies.fibretr.detect import DEFAULT_PARAMS

PAIRS = ['eurusd','gbpusd','usdjpy','usdchf','usdcad','audusd','nzdusd','audcad','audnzd','audjpy',
         'gbpnzd','audchf','euraud','chfjpy','eurgbp','eurchf','eurjpy','eurnzd','eurcad','eurnok',
         'gbpaud','gbpcad','gbpchf','gbpjpy','usdnok','usdzar','usdrub','eurrub','usdmxn','usddkk',
         'eurdkk','usdsek','eursek','cnyrub','tryrub','usdcny','eurcny','usdtry','eurtry','usdsgd','usdils']
SPECS = json.load(open('/home/user/projects/tqa-f/research/h6-fibretr/alfaspecs/ALFA_parsed.json'))
from tqa_f.data.forex_specs import SPECS as SPECS_CANON
YEAR = int(os.environ.get('PRES_YEAR', '2025'))

# Параметры (настраиваются, не у пользователя)
RAT = float(os.environ.get('FV_RAT', '4.0'))      # порог импульса (fibretr дефолт 4)
ATR_N = int(os.environ.get('FV_ATRN', '14'))
W_IN = int(os.environ.get('FV_WIN', '480'))        # окно ожидания лимитки (M1 барах; 480=8ч)
W_OUT = int(os.environ.get('FV_WOUT', '480'))      # горизонт для стоп/тейк + exit-хвост
RR = float(os.environ.get('FV_RR', '0.20'))        # глубина лимитки (доля move)
SA = float(os.environ.get('FV_SA', '1.0'))         # стоп = SA*ATR
DEP = float(os.environ.get('FV_DEP', '0.50'))      # тейк = DEP*move

def canon_point(p):
    s = SPECS_CANON.get(p); return s[1] if s else None

def get_spread_pct(p, median_px):
    point = canon_point(p) or SPECS.get(p,{}).get('point')
    sp_pts = SPECS.get(p,{}).get('spread_pts'); sp_pct = SPECS.get(p,{}).get('spread_pct')
    if sp_pct: return float(sp_pct)
    if sp_pts and point: return float(sp_pts*point)/median_px*100.0
    if sp_pts: return sp_pts*0.0001/max(median_px,1e-9)*100.0
    return 0.0

def load_m1(p):
    bars = load_ticker_bars(p, f'{YEAR}-01-01', f'{YEAR+1}-01-01')
    # detect() принимает datetime ts; приведём
    out = []
    for b in bars:
        dt = b['ts'] if isinstance(b['ts'], datetime) else _to_dt(b['ts'])
        if dt.year != YEAR: continue
        out.append({'ts': dt, 'opn': float(b['opn']), 'hi': float(b['hi']),
                    'lo': float(b['lo']), 'prc': float(b['prc'])})
    return out

def atr_from_series(bars, n=ATR_N):
    hi=np.array([b['hi'] for b in bars],float); lo=np.array([b['lo'] for b in bars],float)
    cl=np.array([b['prc'] for b in bars],float); m=len(bars)
    tr=np.empty(m); tr[0]=hi[0]-lo[0]
    tr[1:]=np.maximum(hi[1:]-lo[1:], np.maximum((hi[1:]-cl[:-1]).abs() if False else np.abs(hi[1:]-cl[:-1]),
                                                np.abs(lo[1:]-cl[:-1])))
    out=np.full(m,np.nan)
    if m>=n:
        cs=np.cumsum(tr); out[n-1]=cs[n-1]/n
        if m>n: out[n:]=(cs[n:]-cs[:-n])/n
    return out

def run_grid_on_fibretr(p, bars):
    cfg = {**DEFAULT_PARAMS, 'rat': RAT, 'atr_n': ATR_N, 'entry': 'both'}
    evs = detect(bars, cfg)
    if not evs: return []
    atr = atr_from_series(bars)
    m = len(bars)
    spr = get_spread_pct(p, float(np.median([b['prc'] for b in bars])))
    rows = []
    # индекс бара по unix-секундам
    ts_int = np.array([int(_to_dt(b['ts']).replace(tzinfo=timezone.utc).timestamp()) for b in bars], dtype='int64')
    hi = np.array([b['hi'] for b in bars]); lo = np.array([b['lo'] for b in bars]); cl = np.array([b['prc'] for b in bars])
    for ev in evs:
        t = int(ev['idx_impulse'])
        if t >= m-1: continue
        d = ev['direction']  # 'LONG' (импульс вверх) / 'SHORT'
        hh = float(ev['hh']); ll = float(ev['ll'])
        move = hh - ll
        if move <= 0: continue
        # конец сессии (бар до выхода)
        end_dt = session_end(bars[t].get('ts'))
        if end_dt is None: continue
        end_pos = int(np.searchsorted(ts_int, int(end_dt.replace(tzinfo=timezone.utc).timestamp()), side='left')) - 1
        if end_pos <= t: continue
        # ATR на баре t
        a_t = atr[t] if np.isfinite(atr[t]) and atr[t]>0 else (hh-ll)/max(RAT,1e-9)
        side = 1 if d=='LONG' else -1       # грид-сторона ПРОТИВ импульса
        if side==1:    # LONG-импульс -> грид SHORT (ловим откат вниз)
            lev = hh - RR*move
            j0 = None
            for j in range(t+1, min(t+1+W_IN, m)):
                if lo[j] <= lev: j0=j; break   # касание лимитки
            if j0 is None: continue
            entry = lev
            a_ent = atr[j0] if (np.isfinite(atr[j0]) and atr[j0]>0) else a_t
            stop = entry + SA*a_ent
            tp   = entry - DEP*move
            ex=None; rsn=None; j_ex=j0
            for j in range(j0+1, min(j0+1+W_OUT, m)):  # и до конца окна/сессии
                if lo[j] <= tp: ex=tp; rsn='take'; j_ex=j; break
                if hi[j] >= stop: ex=stop; rsn='stop'; j_ex=j; break
            if ex is None:
                # хвост: до конца сессии по close
                k = min(j0+W_OUT, m-1, end_pos)
                if k <= j0: continue
                if cl[k] < entry: ex=cl[k]; rsn='tail'
                else: ex=cl[k]; rsn='tail'
            gross = (entry-ex)/entry*100.0
            rows.append((p, str(bars[j0]['ts']), f'rr{RR}','S',side, move, gross, rsn, spr, entry, stop, tp))
        else:          # SHORT-импульс -> грид LONG
            lev = ll + RR*move
            j0 = None
            for j in range(t+1, min(t+1+W_IN, m)):
                if hi[j] >= lev: j0=j; break
            if j0 is None: continue
            entry = lev
            a_ent = atr[j0] if (np.isfinite(atr[j0]) and atr[j0]>0) else a_t
            stop = entry - SA*a_ent
            tp   = entry + DEP*move
            ex=None; rsn=None; j_ex=j0
            for j in range(j0+1, min(j0+1+W_OUT, m)):
                if hi[j] >= tp: ex=tp; rsn='take'; j_ex=j; break
                if lo[j] <= stop: ex=stop; rsn='stop'; j_ex=j; break
            if ex is None:
                k = min(j0+W_OUT, m-1, end_pos)
                if k <= j0: continue
                ex=cl[k]; rsn='tail'
            gross = (ex-entry)/entry*100.0
            rows.append((p, str(bars[j0]['ts']), f'rr{RR}','L',side, move, gross, rsn, spr, entry, stop, tp))
    return rows

def main():
    only = os.environ.get('PRES_PAIRS')
    plist = [x.strip() for x in only.split(',')] if only else PAIRS
    allres=[]
    for p in plist:
        t0=time.time()
        try: bars=load_m1(p)
        except Exception as e: print('skip',p,e,flush=True); continue
        if not bars: print('skip',p,'no data',flush=True); continue
        allres += run_grid_on_fibretr(p, bars)
        print(f'[{p}] {len(bars)} bars {time.time()-t0:.0f}s', flush=True)
    cols=['pair','ts','entry','gside','side','move','gross','rsn','spr','lev','stop','tp']
    df=pd.DataFrame(allres,columns=cols)
    out=n=f'{YEAR}_grid_on_fibretr.csv'
    df.to_csv(out,index=False)
    print(f'\n=== {out}: n={len(df)} ===',flush=True)
    if len(df):
        df['net']=df.gross-df.spr
        print(f'ALL: mean_net={df.net.mean():+.4f}% median={df.net.median():+.4f}% WR={(df.net>0).mean()*100:.0f}% '
              f'ROI_cmp={(1+df.net/100).cumprod().iloc[-1]:.2f}x take={100*(df.rsn=="take").mean():.0f}% stop={100*(df.rsn=="stop").mean():.0f}% tail={100*(df.rsn=="tail").mean():.0f}%', flush=True)
        for k,g in df.groupby('rsn'):
            print(f'  {k}: n={len(g)} mean_net={g.net.mean():+.4f}%',flush=True)
        for k,g in df.groupby('gside'):
            print(f'  gside {k}: n={len(g)} mean_net={g.net.mean():+.4f}% WR={(g.net>0).mean()*100:.0f}%',flush=True)

if __name__=='__main__':
    main()
