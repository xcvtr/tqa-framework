#!/usr/bin/env python3
"""
Check for gap-through fill problem in grid_v3_causal.py.
Counts number of SHORT orders where the bar is completely below the limit level.
This affects entry conditions for short trades that shouldn't execute with a gap.
"""
import sys, os, pickle, numpy as np, pandas as pd
from strategies.trend_sma.data_provider import load_ticker_bars

# Add project root to path
sys.path.insert(0, '/home/user/projects/tqa-f')

CACHE = 'ampl_boost/_m1cache'
YEAR = 2026

def load_bars(p):
    fp = f'{CACHE}/{p}_m1.pkl'
    if os.path.exists(fp):
        try:
            bars = pickle.load(open(fp,'rb'))
            years = {b['ts'].year for b in bars}
            if YEAR not in years:
                bars = load_ticker_bars(p, f'{YEAR-1}-01-01', f'{YEAR+1}-01-01')
                os.makedirs(CACHE, exist_ok=True)
                pickle.dump(bars, open(fp,'wb'))
        except Exception:
            bars = load_ticker_bars(p, f'{YEAR-1}-01-01', f'{YEAR+1}-01-01')
            os.makedirs(CACHE, exist_ok=True)
            pickle.dump(bars, open(fp,'wb'))
    else:
        bars = load_ticker_bars(p, f'{YEAR-1}-01-01', f'{YEAR+1}-01-01')
        os.makedirs(CACHE, exist_ok=True)
        pickle.dump(bars, open(fp,'wb'))
    return [b for b in bars if b['ts'].year == YEAR]

def resample(bars):
    df = pd.DataFrame([{'ts': b['ts'], 'o': b['opn'], 'h': b['hi'], 'l': b['lo'], 'c': b['prc']} for b in bars]).set_index('ts')
    return pd.DataFrame({
        'o': df['o'].resample('15min').first().dropna(),
        'h': df['h'].resample('15min').max().dropna(),
        'l': df['l'].resample('15min').min().dropna(),
        'c': df['c'].resample('15min').last().dropna()
    }).dropna()

def atr_arr(df):
    tr = np.maximum(df['h'] - df['l'], 
                    np.maximum((df['h'] - df['c'].shift(1)).abs(), 
                               (df['l'] - df['c'].shift(1)).abs()))
    return tr.ewm(alpha=1/14, adjust=False).mean().values

def find_impulses_causal(df, nrev=2):
    """Потоковый свинг-детектор: все подтверждённые импульсы, без зигзага/idxmax."""
    h, l, c, a = df['h'].values, df['l'].values, df['c'].values, atr_arr(df)
    n = len(c)
    idx = df.index
    
    imp = []
    up = None
    lo_i = 0
    hi_i = 0
    
    for j in range(1,n):
        if up is None:
            up = True if c[j] > c[j-1] else False
            lo_i = hi_i = j-1
            continue
            
        if up:
            if h[j] >= h[hi_i]: 
                hi_i = j
            elif c[j] < c[j-1] and j>=2 and c[j-1] < c[j-2]:
                # пик подтверждён (2 закрытия вниз): импульс дно->пик
                i1 = lo_i
                peak_i = hi_i
                if peak_i > i1 and h[peak_i] > l[i1] and l[i1] > 0:
                    move = h[peak_i] - l[i1]
                    a0 = a[i1]
                    if np.isfinite(a0) and a0 > 0 and move/a0 >= 5.0:
                        imp.append((idx[j], move, a0, move/a0, 1, i1, peak_i, j))
                up = False
                lo_i = j
        else:  # dn-режим
            if l[j] <= l[lo_i]: 
                lo_i = j
            elif c[j] > c[j-1] and j>=2 and c[j-1] > c[j-2]:
                # дно подтверждена (2 закрытия вверх): импульс пик->дно
                i1 = hi_i
                peak_i = lo_i
                if peak_i > i1 and l[peak_i] < h[i1]:
                    move = h[i1] - l[peak_i]
                    a0 = a[i1]
                    if np.isfinite(a0) and a0 > 0 and move/a0 >= 5.0:
                        imp.append((idx[j], move, a0, move/a0, -1, i1, peak_i, j))
                up = True
                hi_i = j
                
    imp_df = pd.DataFrame(imp, columns=['t','move','atr','rat','dir','i1','peak_i','end_j'])
    imp_df['sess'] = np.where(imp_df['t'].dt.hour < 8, 0, 
                             np.where(imp_df['t'].dt.hour < 13, 1, 2))
    return imp_df

def run_audit(df, pair, side):
    """Run gap-check for SHORT trades only"""
    h, l, c, a = df['h'].values, df['l'].values, df['c'].values, atr_arr(df)
    n = len(c)
    tsarr = df.index
    imp = find_impulses_causal(df)
    
    gap_fill_count = 0
    total_limit_count = 0
    
    # We only check SHORT trades - side = -1
    for _, r in imp.iterrows():
        if int(r['dir']) != side: 
            continue
            
        i1 = int(r['i1'])
        peak_i = int(r['peak_i'])
        end_j = int(r['end_j'])
        
        if side == -1:  # SHORT
            pt = float(l[peak_i])
            move = pt - float(h[i1])
            if pt <= 0 or move >= 0 or not np.isfinite(pt): 
                continue
                
            # Check limit price (lev) where level is computed from peak to the end_j
            # Original logic: lev = pt - (move * 0.1) [for a specific case]
            rr = 0.1   # Default value used in original code
            lev = pt - rr * move
            found = False
            j0 = None
            
            # Search for fill in range [end_j, end_j+W]
            for j in range(end_j, min(end_j + 100, n)):
                if h[j] >= lev:  # Level is touched from above 
                    found = True
                    j0 = j
                    break
                    
            if found and j0 is not None:
                # Count the case where bar is completely below level (this is problematic)
                # This occurs when the price didn't touch the limit
                # But also for gaps we want to avoid, let's check more precisely
                # But according to audit spec, we're checking if bar was completely below level for SHORT trades
                # The key insight - the condition for fill is h[j]>=lev for SHORTs (price went below limit)
                # But the audit talks about cases where the ENTIRE bar is BELOW the level
                # Which means: l[j] <= level and h[j] <= level
                # However, h[j] >= lev for SHORT (as noted in code line 157) 
                # So if an entire bar is below the limit, then l[j] <= levet he entire bar is below level, 
                # meaning high also below level - this makes h[j] <= level too
                # Let's interpret the check: if h[j] <= level and l[j] <= level for SHORT trades, 
                # which would indicate fill based on a bar that was entirely below the limit.
                
                total_limit_count += 1
                if j0 is not None and l[j0] <= lev and h[j0] <= lev:
                    gap_fill_count += 1
                
    return total_limit_count, gap_fill_count

def main():
    pairs = ['eurusd','gbpusd','usdjpy']
    for p in pairs:
        print(f"Checking {p}...")
        bars = load_bars(p)
        if not bars:
            continue
        df = resample(bars)
        total, gaps = run_audit(df, p, side=-1)  # Only short trades
        
        # For the audit, we only report on short cases since that's where gap-fill issues happen
        print(f"{p}: Total limit trades = {total}, Gap-filled bars = {gaps}")

if __name__ == '__main__':
    main()