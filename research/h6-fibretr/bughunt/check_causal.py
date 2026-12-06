"""Баг-хант fibretr: (1) каузальность детектора/событий, (2) спред/юниты.
Запуск: python3 check_causal.py"""
import os, sys
import numpy as np

BASE = '/home/user/projects/tqa-f/'
sys.path.insert(0, BASE)
sys.path.insert(0, BASE + 'research/h6-fibretr')
os.environ.setdefault('FB_TF', '15min')

import fibretr_mtm_amp as FB
from strategies.trend_sma.data_provider import load_ticker_bars
from strategies.fibretr.detect import detect
from tqa_f.data.forex_specs import SPECS

FB.X, FB.ENTRY, FB.L, FB.RAT, FB.ATR_N = 70, 'both', 5, 4.0, 14

PAIRS = 'eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audjpy,chfjpy,eurgbp,eurjpy,gbpchf,gbpjpy'.split(',')


def k_ev(e):
    return (e[1], round(e[3], 6), round(e[4], 6), e[6])


print('=== T1 каузальность make_events (truncation invariance) ===')
for p in ('eurusd', 'usdjpy', 'gbpjpy'):
    bars = load_ticker_bars(p, '2026-09-01', '2026-10-01')
    b15 = FB.resample(bars)
    full = FB.make_events(p, b15)
    print(f'{p}: b15={len(b15)} events={len(full)}')
    for frac in (0.25, 0.5, 0.75):
        ci = int(len(b15) * frac)
        cut = int(b15[ci]['ts'].timestamp())
        A = {k_ev(e) for e in full if e[1] < cut}
        B = {k_ev(e) for e in FB.make_events(p, b15[:ci])}
        print(f'  cut={frac:.2f} full_before={len(A)} trunc={len(B)} '
              f'EXTRA(взгляд в будущее)={len(B - A)} LOST={len(A - B)}')
        for x in list(B - A)[:3]:
            print('    extra:', x)
        for x in list(A - B)[:3]:
            print('    lost :', x)

print('=== T2 каузальность detect (idx/hh/ll) ===')
p = 'eurusd'
bars = load_ticker_bars(p, '2026-09-01', '2026-10-01')
b15 = FB.resample(bars)
cfg = {'X': 70, 'entry': 'both', 'L': 5, 'rat': 4.0, 'atr_n': 14}
full = {e['idx_impulse']: (e['direction'], round(e['hh'], 6), round(e['ll'], 6)) for e in detect(b15, cfg)}
for frac in (0.3, 0.6, 0.9):
    ci = int(len(b15) * frac)
    part = {e['idx_impulse']: (e['direction'], round(e['hh'], 6), round(e['ll'], 6))
            for e in detect(b15[:ci], cfg)}
    lim = ci - 2
    A = {k: v for k, v in full.items() if k < lim}
    B = {k: v for k, v in part.items() if k < lim}
    diff = [(k, A.get(k), B.get(k)) for k in set(A) | set(B) if A.get(k) != B.get(k)]
    print(f'  cut={frac:.2f} common={len(A)} diff={len(diff)} {diff[:3]}')

print('=== T3 спред: SPECS -> цена ===')
for p in PAIRS:
    c, pt, pip, sp = SPECS[p][0], SPECS[p][1], SPECS[p][2], SPECS[p][3]
    px = c * pt
    print(f'{p:7s} spread={sp:5.1f}p price={px:.5f} на_1лот_usd={sp * px:8.2f}')
