#!/usr/bin/env python3
"""Зигзаг-детект огромных импульсов на крупном TF (>=15м).
Ресемплирует M1 из CH на 15m/30m/1h, зигзагом (pivot-based) находит
движения между разворотами, измеряет их в ATR(TF). Выводит распределение
ratio по TF: сколько импульсов 5+/8+/10+ ATR, топ-1/сессия.
"""
import sys, json
import numpy as np
import pandas as pd

sys.path.insert(0, '/home/user/projects/tqa-f')
from strategies.trend_sma.data_provider import load_ticker_bars

PAIRS = ['eurusd','gbpusd','usdjpy','usdchf','usdcad','audusd','xauusd','eurjpy','eurgbp']
YEAR = 2025
ATR_N = 14
PIVOT = {'15min':3, '30min':5, '1h':7, '4h':8}  # min баров в плече для pivot

def resample_minutes(bars, rule):
    df = pd.DataFrame([{'ts': b['ts'], 'o': b['opn'], 'h': b['hi'], 'l': b['lo'],
                        'c': b['prc']} for b in bars])
    df = df.set_index('ts')
    o = df['o'].resample(rule).first().dropna()
    h = df['h'].resample(rule).max().dropna()
    l = df['l'].resample(rule).min().dropna()
    c = df['c'].resample(rule).last().dropna()
    out = pd.DataFrame({'o': o, 'h': h, 'l': l, 'c': c}).dropna()
    return out

def atr(df, n=ATR_N):
    tr = np.maximum(df['h'] - df['l'],
          np.maximum((df['h'] - df['c'].shift(1)).abs(), (df['l'] - df['c'].shift(1)).abs()))
    return tr.ewm(alpha=1/n, adjust=False).mean()

def zigzag(df, min_bars):
    """Зигзаг по пивотам: возвращает список (start_idx, end_idx, sign, pips_move, atr_start)."""
    o, h, l, c = df['o'].values, df['h'].values, df['l'].values, df['c'].values
    a = atr(df).values
    n = len(c)
    piv_high, piv_low = [], []
    look = min_bars
    for i in range(look, n - look):
        win_h, win_l = h[i-look:i+look+1], l[i-look:i+look+1]
        if h[i] == win_h.max() and h[i] > h[i-1]:
            piv_high.append(i)
        if l[i] == win_l.min() and l[i] < l[i-1]:
            piv_low.append(i)
    piv = sorted(piv_high + piv_low, key=lambda x: x)
    # импульсы между последовательными разворотами
    moves = []
    for i in range(len(piv) - 1):
        i0, i1 = piv[i], piv[i+1]
        seg = slice(i0, i1+1)
        up = l[i1] > l[i0] or h.max() if False else (c[i1] > c[i0])
        if h[i0:i1+1].max() - l[i0] > l[i1:i1+1][0] if False else True:
            direction = 1 if (c[i1] > c[i0]) else -1
            move = (h[i0:i1+1].max() - l[i0:i1+1].min())
            a0 = a[i0] if np.isfinite(a[i0]) and a[i0]>0 else np.nan
            moves.append((i0, i1, direction, move, a0))
    return moves

def sess_hour(ts):
    return ts.hour

def run(rule, min_bars, min_rat):
    rows = []
    for p in PAIRS:
        bars = load_ticker_bars(p)
        bars = [b for b in bars if b['ts'].year == YEAR]
        if not bars:
            continue
        df = resample_minutes(bars, rule)
        a = atr(df)
        for (i0,i1,d,mv,a0) in zigzag(df, min_bars):
            if not np.isfinite(a0) or a0 <= 0:
                continue
            rows.append((p, df.index[i0], df.index[i1], mv, a0, mv/a0, d))
    r = pd.DataFrame(rows, columns=['pair','t0','t1','move','atr','rat','dir'])
    r['day'] = r['t0'].dt.date
    r['hr'] = r['t0'].dt.hour
    # сессии как в каноне: 0:0-8, 1:8-13, 2:13-22
    r['sess'] = np.where(r['hr']<8,0,np.where(r['hr']<13,1,2))
    # топ-1 по move на (day,sess)
    top = r.loc[r.groupby(['pair','day','sess'])['rat'].idxmax()]
    nn=len(r); nt=len(top)
    def frac(x): return 100*np.mean(r.rat>=x)
    global WR
    print(f"\n== TF={rule} pivot={min_bars}  импульсов={nn} топ1/сессия={nt} ==")
    print(f"  rat: min={r.rat.min():.1f} med={r.rat.median():.1f} p75={r.rat.quantile(.75):.1f} p90={r.rat.quantile(.9):.1f} max={r.rat.max():.1f}")
    for th in [5,8,10,12,15,20]:
        print(f"  >=>{th}A: {frac(th):.1f}%  (топ1: {100*np.mean(top.rat>=th):.1f}%)")
    # топ-1 распределение по верхним квантилям
    print(f"  топ1 rat: med={top.rat.median():.1f} p90={top.rat.quantile(.9):.1f} max={top.rat.max():.1f}")
    return r, top

if __name__ == '__main__':
    for rule,mb in [('15min',3),('30min',5),('1h',7),('4h',8)]:
        try:
            run(rule, mb, 0)
        except Exception as e:
            print(rule, 'ERR', e)
