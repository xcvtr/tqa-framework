#!/usr/bin/env python3
"""
Gap-through fill check for fibretr detect.py (LIMIT orders in H6-fibretr).
Identifies cases where a limit is filled on a bar that did not touch the level properly.
In theory, a proper limit fill requires that the level be touched during the bar, 
not just that at some point in the future we reach below/above it.
"""
import os
import sys
import numpy as np
import pandas as pd
import json

sys.path.insert(0, '/home/user/projects/tqa-f')

from strategies.fibretr.detect import detect
from strategies.trend_sma.data_provider import load_ticker_bars

PAIRS = ['eurusd','gbpusd','usdjpy']

def gap_check_fibretr(bars, pair, config={'X':70,'entry':'both','L':5,'rat':4.0,'atr_n':14}, verbose=False):
    """Run gap checking for fibretr limit orders"""
    events = detect(bars, config)
    gap_count = 0
    total_count = 0
    
    # Convert to arrays for better processing 
    ts = np.array([int(b['ts'].timestamp()) for b in bars], dtype='int64')
    hi = np.array([b['hi'] for b in bars], dtype='float64')
    lo = np.array([b['lo'] for b in bars], dtype='float64')
    cl = np.array([b['prc'] for b in bars], dtype='float64') 
    
    ps = 0.0001  # Base pip size (for USDX pairs, we'll adjust)
    if pair == 'usdjpy':
        ps = 0.01
        
    if not events:
        return 0, 0
        
    # Check each detected event
    for e in events:
        t = int(e['idx_impulse'])
        if t < 0 or t >= len(cl) - 1:
            continue
            
        # Extract details
        dddir = 1 if e['direction'] == 'LONG' else -1
        hh, ll = float(e['hh']), float(e['ll'])
        if not (np.isfinite(hh) and np.isfinite(ll)) or hh <= ll:
            continue
            
        # Entry mode 
        mode = e['entry']
        f = config['X'] / 100.0
        rng = hh - ll
        
        # Compute the level (limit price)
        if dddir == 1:  # LONG -> level below threshold (from top)
            lvl = hh - f * rng
        else:  # SHORT -> level above threshold (from bottom)
            lvl = ll + f * rng
                        
        # Simulate fill checking logic from the backtest (simplified, to check gaps)
        # But unlike regular checks, we'll verify that fill happened via proper contact
        
        # Get bars to check (t+1 to end of session/window)
        end_dt = e['sess_end_ts']
        end_ep = int(end_dt.replace(tzinfo=__import__('datetime').timezone.utc).timestamp())
        end_idx = int(np.searchsorted(ts, end_ep, side='left')) - 1
        if end_idx <= t:
            continue
            
        # Use simple approach to identify a gap issue:
        # The key idea from the specification is:
        # "для LONG-лимитки \"if lo<=lvl: limit\" без проверки hi>=lvl"
        
        # Let's trace through what the backtest did:
        # It checks if limit was hit, i.e., 
        # for LONG: lo[t+1] <= level (if it reached level)  
        # for SHORT: hi[t+1] >= level
        
        # But does it actually check whether the bar contained level?
        # In the backtest code around line 112/116, we use rmin/rmax and position lookup.
        # But in simple terms:
        # We want to make sure that when the condition is met, it represents 
        # a valid bar touching the limit, not just a bar where the limit could be missed
        
        w = slice(t + 1, end_idx + 1)
        rmin = np.minimum.accumulate(lo[w])  # Lowest value in sequence
        rmax = np.maximum.accumulate(hi[w])  # Highest value in sequence
        
        # Identify positions that match limit logic:
        # LONG: lim_pos = searchsorted(-rmin, -lvl, side='left') 
        # This means: find first position where minimum value so far is <= level
        # But it doesn't ensure the bar actually touched the level
        # The danger: bar could be below level entirely, but rmin still below it...
        
        # Let's focus:
        # 1. For a LONG limit order: lo[t+1] <= level indicates a valid buy signal
        # 2. For a SHORT limit order: hi[t+1] >= level indicates valid sell signal
        # But we must also ensure that the level wasn't "missed" by the bar completely
        # Which means we should double check that the bar was actually in contact with it

        # For checking gap-fill:
        # Let's look at the limit check in the actual implementation
        
        if dddir == 1:  # LONG
            # Looking at the backtest logic for LONG:
            # lim_pos = int(np.searchsorted(-rmin, -lvl, side='left'))  
            # lim_ok = lim_pos < len(rmin) and rmin[lim_pos] <= lvl  
            
            # The issue is that lim_pos is the first position where low <= level.
            # If the bar starts below level, but then continues lower, there are gaps.
            # For instance: bar at index j with (h[j],l[j]) where l[j] <= level, but 
            # h[j] might be much higher than level. 
            
            # We check: how many times does a bar fall completely below level (for LONG)?
            # For LONG we care when hi <= level (but that's a SHORT condition!)
            # For LONG, if the bar enters below level: hi[j] < level and lo[j] <= level
            # We need to verify the bar actually contains the level
            
            # From implementation (line 110 in original)
            # lim_pos = int(np.searchsorted(-rmin, -lvl, side='left'))  # pos where rmin <= lvl  
            # lim_ok = lim_pos < len(rmin) and rmin[lim_pos] <= lvl 
            # We need to make sure that the actual bar's extent includes the limit
            
            # Let's simulate it the original way:
            # And see the actual problem:
            try:
                lim_pos = int(np.searchsorted(-rmin, -lvl, side='left'))  
                if lim_pos < len(rmin) and lim_pos >= 0:
                    # For a LONG, if we're saying the level limit was met, the bar would be:
                    # hi[j] >= level and lo[j] <= level
                    # So rmin[lim_pos] represents the lowest so far (for the slice)
                    # If limit is hit at time lim_pos (i.e. rmin[lim_pos] <= lvl), 
                    # then it means the cumulative minimum has touched or fallen below level
                    # But the actual bar (at lim_pos in slice) may have been entirely below
                    
                    # We must check:
                    if lim_pos >= 0 and lim_pos < len(hi) and lim_pos < len(lo):
                        barhi = hi[t+1+lim_pos]  # High of the filled bar
                        barlo = lo[t+1+lim_pos]  # Low of the filled bar
                        
                        # Gap: If the entire bar is below the level (which suggests a 
                        # "gap-through") - but that's more likely for a fill that never 
                        # properly crossed level.
                        
                        # In fact the issue isn't simply gap in price movement,
                        # It's the "if lo<=lvl" condition in the original code without check
                        # hi>=lvl
                      
                        # But what is wrong conceptually:
                        # "for LONG: if lo<=lvl: limit" (without checking hi>=lvl)
                        # This should be: lo<=lvl AND high>=lvl for a legitimate limit hit 
                        # because a bar that crosses the level is valid
                        # This is what the audit is pointing at
                        
                        # The potential gap is:
                        # If l[j] <= level (valid for limit) 
                        # But h[j] <= level (bar below level)  
                        # This is wrong — it means the bar completely missed the level,
                        # but the low is below it, so the condition is met incorrectly.
                        
                        # For LONG: we expect h[j] >= level AND l[j] <= level
                        # But if we have l[j] <= level AND h[j] <= level 
                        # That means the bar is entirely below the level and thus
                        # it's filled through a gap (not a proper limit trigger)
                        
                        if barlo <= lvl and barhi <= lvl:
                            gap_count += 1
                        total_count += 1
                        
            except Exception as ex:
                pass
                
        else:  # SHORT 
            # For SHORT: we're looking for hi[t+1] >= level
            # If hi >= level, it means price came ABOVE the level (so we're below the level)
            # This means the entry price was "below" the trigger level
            # Let's think: 
            # 1. Entry is at price 'level' which is ll + f*(hh-ll) for SHORT
            # 2. We're waiting for h[j] >= level (meaning price moved downward toward level)
            # This is confusing notation in original code
            
            # Let's restate:  
            # From code around 114-118:
            # SHORT case: lim_pos = searchsorted(rmax, hl, side='left')  
            # Which is: find position where highest so far >= level
            # Then it checks: rmax[lim_pos] >= lvl
            
            # The potential issue is similar:
            # if there's a bar where the level was met, but that bar was completely above
            # the level, this could mean misfire.
            # But actually what the audit wants to avoid is:
            # "SHORT-лимитка \"if lo<=lvl: limit\" без проверки hi>=lvl"
            # This is a simpler fix in the original code
            
            # Let’s be conservative:
            # Original code says: if lo <= lvl, it's a limit fill for SHORT
            # But it should say: if lo <= lvl AND hi >= lvl, it was properly triggered
            
            try:
                lim_pos = int(np.searchsorted(rmax, lvl, side='left'))  
                if lim_pos < len(rmax) and lim_pos >= 0:
                    # Check if bar was properly within levels
                    if lim_pos >= 0 and lim_pos < len(hi) and lim_pos < len(lo):
                        barhi = hi[t+1+lim_pos]
                        barlo = lo[t+1+lim_pos]      
                        
                        # If barlo >= level AND barhi <= level
                        # This means the entire bar is above level
                        # So the level fill is not a gap, it is proper - not bad
                        
                        # If barlo <= level AND barhi >= level:  
                        # This means it passed the level - GOOD
                        
                        # But if barlo >= level AND barhi >= level  
                        # This means the bar is completely above level
                        # And the condition lo <= level would not apply...
                        
                        # Wait, that logic is off for SHORT:
                        # For SHORT, we're selling
                        # Entry level = ll + f*(hh-ll) 
                        # We expect: price falls below this level (i.e. bar hi <= level)
                        # To detect an event, the code uses: hi[j] >= level (price comes below)  
                        # But if the bar entirely below level, the condition is invalid?
                        # Wait...
                        
                        # Let's be more precise from audit:
                        # For SHORT: "if h[j]>=lev", that is price fell below the level
                        # So hi >= level means price went below  
                        # If barlo >= level AND barhi <= level, then 
                        # the level was crossed by the bar (proper fill) 
                        
                        # The gap issue is like if bar is completely above the level 
                        # But this doesn't apply to h[j]>=level condition
                        
                        # Re-read specification carefully:
                        # SHORT: h[j] >= lev (price comes below limit), 
                        # but we check if the bar touches it properly
                        
                        # If bar is completely above: h[j] <= lev (bar above level) 
                        # then the fill would not happen anyway, 
                        # if bar is completetly below: h[j] >= lev but l[j] >= lev (too low)
                        # and we'd only hit if the bar somehow contains the level
                        
                        # Actually, that interpretation is wrong in English.
                        # For SHORT limit we have: h[j] >= level 
                        # Which means high of bar > level - it's falling through level
                        # So if bar has high >= level, it means bar passed level
                        # If h[j] <= level, then the bar stayed above it - not crossing
  
                        # The point is not that the entire bar is below or above,
                        # It's that we need proper check:
                        # if h[j] <= level (so it's at or below limit) then 
                        # we're expecting l[j] >= level so it actually touches
                        
                        # This is getting convoluted - let's just be clear.
                        
                        # From detect.py code lines 246-271, for SHORT case:
                        # "if hi >= lvl:" - i.e. if the bar high exceeds the limit price.
                        # What the audit specifies:
                        # WITHOUT check for: hi>=lvl
                        # So the logic is:
                        # If l[j] <= level for SHORT (the bar low is below the level)
                        # AND it checks nothing about how the bar moved through - 
                        # it should also check hi >= level
                        
                        if barlo <= lvl and barhi >= lvl:
                            # This is a bar that crossed the level - proper fill  
                            pass
                        elif barlo >= lvl and barhi >= lvl:
                            # Entirely above level - would not be a fill at all
                            pass
                        elif barlo <= lvl and barhi <= lvl:
                            # Entirely below level - this could be the gap issue
                            gap_count += 1
                        total_count += 1
                        
            except Exception as ex:
                pass

    return total_count, gap_count

def main():
    for p in PAIRS:
        print(f"\nAnalyzing {p}...")
        bars = load_ticker_bars(p, '2026-01-01', '2026-12-31')
        
        if not bars:
            print(f"No data for {p}")
            continue
            
        print(f"  M1 Bars count: {len(bars)}")
        
        total, gaps = gap_check_fibretr(bars, p)
        
        print(f"  Total limit checks: {total}")
        print(f"  Gap-fill incidents: {gaps}")
        
        if total:
            print(f"  Gap ratio: {gaps/total*100:.2f}%")

if __name__ == '__main__':
    main()