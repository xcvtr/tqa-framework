#!/usr/bin/env python3
"""Сравнить te (et) фибо-сделок движка vs unified на баре 7665."""
import os
os.environ.setdefault('PRES_YEAR','2026')
import numpy as np, pandas as pd
import portfolio_backtest as PB
import run_fibretr_live as R

fg = PB.fibo_trades_unified()
# unified: (pair,et,xt,en,st,hh,short)
uni = {}
for t in fg:
    p,et,xt,en,st,hh,sh = t
    uni[(p,round(en,8))] = (int(et), int(xt))

df = pd.DataFrame([('fibo',)+t for t in fg], columns=['strat','pair','ts_entry','ts_exit','entry','stop','hh','short'])
prs = sorted(set(df['pair']))
raw={}
for p in prs:
    bb = PB.FB.load_ticker_bars(p,'2026-01-01','2026-12-31')
    if bb: raw[p]=bb
cfg = R.load_cfg(pg=None)
eng = R.LiveEngine(cfg)
eng.load_batch(raw)
ft = eng._fibo_trades()
enguni={}
# eng: ('fibo',pair,te,tx,en,st,0.0,short)
for t in ft:
    p,te,tx,en,st,h,sh = t[1],t[2],t[3],t[4],t[5],t[6],t[7]
    enguni[(p,round(en,8))] = (int(te), int(tx))

print('unified',len(uni),'eng',len(enguni))
common=set(uni)&set(enguni)
print('common',len(common),'only_u',len(set(uni)-set(enguni)),'only_e',len(set(enguni)-set(uni)))
te_diff=[k for k in common if uni[k]!=enguni[k]]
print('te/tx DIFF in common:',len(te_diff))
for k in te_diff[:25]: print('  ',k,'uni',uni[k],'eng',enguni[k])
# проверим именно бар 7665 — покажем все общие с te в диапазоне
BAR=7665
print('--- common сделки, все te (для поиска бара) ---')
# выведем сделки usdjpy/usdchf/usdcad (те что на баре 7665 в diff)
for k in common:
    if k[0] in ('usdjpy','usdchf','usdcad'):
        print('  ',k,'uni',uni[k],'eng',enguni[k])
