#!/usr/bin/env python3
"""Сетка пирамидинга и тормоза DD по годам -> research/h6-fibretr/pyr/results.csv"""
import os, re, subprocess, sys, csv
from concurrent.futures import ThreadPoolExecutor

ROOT = '/home/user/projects/tqa-f'
OUT = f'{ROOT}/research/h6-fibretr/pyr'
PAIRS = 'eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,audjpy,chfjpy,eurjpy,gbpjpy,xauusd'
BASE = dict(PRES_PAIRS=PAIRS, SPREAD='1', SLIP='0.0001', MAXLEV='15', PLEV='25', STOPMODE='touch')

CFG = {
    'base_nr':  dict(REINV='0'),
    'comp':     dict(REINV='1'),
    'comp_dd05': dict(REINV='1', DDPROT='0.05', DDMAX='0.15'),
    'comp_dd10': dict(REINV='1', DDPROT='0.10', DDMAX='0.20'),
    'comp_dd15': dict(REINV='1', DDPROT='0.15', DDMAX='0.30'),
    'comp_dd12_20': dict(REINV='1', DDPROT='0.12', DDMAX='0.20'),
    'comp_dd12_20_f25': dict(REINV='1', DDPROT='0.12', DDMAX='0.20', DDFLOOR='0.25'),
    'comp_dd10_20_f25': dict(REINV='1', DDPROT='0.10', DDMAX='0.20', DDFLOOR='0.25'),
    'pyr_5_2_1': dict(REINV='0', PYR_ADD='0.5', PYR_MAX='2', PYR_STEP='1.0'),
    'pyr_5_2_15': dict(REINV='0', PYR_ADD='0.5', PYR_MAX='2', PYR_STEP='1.5'),
    'pyr_10_2_10': dict(REINV='0', PYR_ADD='1.0', PYR_MAX='2', PYR_STEP='1.0'),
    'pyr_10_2_15': dict(REINV='0', PYR_ADD='1.0', PYR_MAX='2', PYR_STEP='1.5'),
    'pyr_5_3_10': dict(REINV='0', PYR_ADD='0.5', PYR_MAX='3', PYR_STEP='1.0'),
    'pyr_10_3_10': dict(REINV='0', PYR_ADD='1.0', PYR_MAX='3', PYR_STEP='1.0'),
    'comp_pyr_5_2_1': dict(REINV='1', PYR_ADD='0.5', PYR_MAX='2', PYR_STEP='1.0'),
    'comp_pyr_5_2_1_dd': dict(REINV='1', PYR_ADD='0.5', PYR_MAX='2', PYR_STEP='1.0', DDPROT='0.10', DDMAX='0.20'),
    'comp_pyr_10_2_1_dd': dict(REINV='1', PYR_ADD='1.0', PYR_MAX='2', PYR_STEP='1.0', DDPROT='0.10', DDMAX='0.20'),
    # трейлинг: k-дистанция от экстремума в sd, act — активация в sd
    'tr_k10_a10': dict(REINV='1', TRAILK='1.0', TRAILACT='1.0'),
    'tr_k15_a10': dict(REINV='1', TRAILK='1.5', TRAILACT='1.0'),
    'tr_k10_a05': dict(REINV='1', TRAILK='1.0', TRAILACT='0.5'),
    'tr_k05_a10': dict(REINV='1', TRAILK='0.5', TRAILACT='1.0'),
    'tr_k20_a10': dict(REINV='1', TRAILK='2.0', TRAILACT='1.0'),
    'tr_k10_a10_dd': dict(REINV='1', TRAILK='1.0', TRAILACT='1.0', DDPROT='0.10', DDMAX='0.20'),
    'tr_k03_a10': dict(REINV='1', TRAILK='0.3', TRAILACT='1.0'),
    'tr_k05_a05': dict(REINV='1', TRAILK='0.5', TRAILACT='0.5'),
    'tr_k07_a10': dict(REINV='1', TRAILK='0.7', TRAILACT='1.0'),
    'tr_k03_a05': dict(REINV='1', TRAILK='0.3', TRAILACT='0.5'),
    'tr_k07_a05': dict(REINV='1', TRAILK='0.7', TRAILACT='0.5'),
}

def one(args):
    year, name, extra = args
    log = f'{OUT}/{name}_{year}.log'
    if os.path.exists(log) and 'PORTFOLIO' in open(log, errors='ignore').read():
        pass
    else:
        env = dict(os.environ, PRES_YEAR=str(year), **BASE, **extra)
        with open(log, 'w') as fo:
            subprocess.run([sys.executable, 'research/h6-fibretr/portfolio_backtest.py'],
                           cwd=ROOT, env=env, stdout=fo, stderr=subprocess.STDOUT)
    txt = open(log, errors='ignore').read()
    m = re.search(r'^PORTFOLIO.*$', txt, re.M)
    if not m:
        return dict(year=year, cfg=name, ret=None, mdd=None, err=txt[-200:].replace('\n', ' '))
    line = m.group(0)
    g = lambda k: float(re.search(rf'{k}=([-+0-9.]+)', line).group(1))
    pyr = re.search(r'pyr\[n=(\d+)', line)
    dd = re.search(r'ddprot\[.*?bars=(\d+) min=([0-9.]+)', line)
    return dict(year=year, cfg=name, ret=g('ret'), mdd=g('MaxDD'), ddhl=g('DDhl'),
                wr=g('WR'), fills=g('filled'), stops=g('stops'), util=g('max_util'),
                pyr=int(pyr.group(1)) if pyr else 0,
                trail=(re.search(r'trail\[k=([0-9.]+) act=([0-9.]+)\]', line).group(0) if 'trail[' in line else ''),
                ddbar=int(dd.group(1)) if dd else 0,
                ddmin=float(dd.group(2)) if dd else 1.0)

if __name__ == '__main__':
    years = [int(y) for y in (sys.argv[1:] or ['2026'])]
    only = os.environ.get('ONLY','')
    jobs = [(y, n, e) for y in years for n, e in CFG.items() if not only or n.startswith(tuple(only.split(',')))]
    with ThreadPoolExecutor(max_workers=int(os.environ.get('WORKERS','3'))) as ex:
        res = list(ex.map(one, jobs))
    out = f'{OUT}/results_{"_".join(map(str, years))}.csv'
    with open(out, 'w', newline='') as fo:
        w = csv.DictWriter(fo, fieldnames=list(res[0].keys()))
        w.writeheader(); w.writerows(res)
    for r in sorted(res, key=lambda r: (r['year'], -(r['ret'] or -1e9))):
        print(f"{r['year']} {r['cfg']:<18} ret={r['ret']}% mdd={r['mdd']}% wr={r['wr']} "
              f"pyr={r['pyr']} ddbar={r['ddbar']} fills={r['fills']} {r.get('err','')}")
    print('CSV', out)
