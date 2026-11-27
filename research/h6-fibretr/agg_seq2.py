#!/usr/bin/env python3
"""Сводная таблица base/trail/pyr по 13 парам из research/h6-fibretr/ptrades/*.json."""
import json, os
import numpy as np

D = '/home/user/projects/tqa-f/research/h6-fibretr/ptrades'
names = ['nzdusd','usdchf','eurgbp','usdcad','eurjpy','gbpjpy','audjpy',
         'euraud','gbpusd','usdjpy','eurusd','xauusd','audusd']

rows = []
for tk in names:
    f = os.path.join(D, tk + '.json')
    if not os.path.exists(f):
        rows.append((tk, None)); continue
    d = json.load(open(f))
    if any(k not in d for k in ('base','trail','pyr')):
        rows.append((tk, None)); continue
    b = np.array(d['base'], float)[:,1]
    t = np.array(d['trail'], float)[:,1]
    p = np.array(d['pyr'], float)[:,1]
    rows.append((tk, len(b), b.sum(), t.sum(), p.sum()))

hdr = f"{'pair':8s}{'n':>7s}{'base$':>12s}{'trail$':>12s}{'pyr$':>12s}{'trail/base':>10s}{'pyr/base':>10s}"
print(hdr); print('-' * len(hdr))
tot=[0,0,0]
for r in rows:
    if r[1] is None:
        print(f"{r[0]:8s} MISSING"); continue
    tk,n,sb,st,sp = r
    tot[0]+=sb; tot[1]+=st; tot[2]+=sp
    print(f"{tk:8s}{n:7d}{sb:12,.0f}{st:12,.0f}{sp:12,.0f}{st/sb:10.2f}{sp/sb:10.2f}")
print('-' * len(hdr))
print(f"{'TOTAL':8s}{'':7s}{tot[0]:12,.0f}{tot[1]:12,.0f}{tot[2]:12,.0f}{tot[1]/tot[0]:10.2f}{tot[2]/tot[0]:10.2f}")