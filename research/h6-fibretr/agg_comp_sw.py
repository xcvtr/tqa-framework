#!/usr/bin/env python3
"""Агрегация свипа силы компаунда g для h6-fibretr (41 FX)."""
import json, os, sys
import numpy as np

SWDIR = '/home/user/projects/tqa-f/research/h6-fibretr/ampl_boost_sw'
G_VALUES = [0.03, 0.06, 0.10, 0.15, 0.20, 0.25, 0.30, 0.40, 0.60]

def main():
    files = sorted(f for f in os.listdir(SWDIR) if f.endswith('.json'))
    if not files:
        print('NO RESULTS'); sys.exit(1)
    rows = []
    for f in files:
        with open(os.path.join(SWDIR, f)) as fh:
            d = json.load(fh)
        rows.append(d)
    print(f'pairs: {len(rows)}')
    G = G_VALUES
    # per-g stats across pairs
    print(f'\n{"g":>5} | {"n_win":>5} | {"avg_roi":>8} | {"med_roi":>8} | {"avg_mdd":>7} | {"med_mdd":>7} | {"avg_net":>11} | {"med_net":>11} | {"vs_base_wins":>12}')
    n_pairs = len(rows)
    for g in G:
        rois, mdds, nets = [], [], []
        for d in rows:
            gr = next((x for x in d['grid'] if abs(x['g'] - g) < 1e-9), None)
            if gr is None:
                continue
            rois.append(gr['roi']); mdds.append(gr['mdd']); nets.append(gr['net'])
        if not rois:
            continue
        wins = sum(1 for d in rows for gr in d['grid'] if abs(gr['g'] - g) < 1e-9 and d.get('base_roi') is not None and gr['roi'] > d['base_roi'])
        print(f'{g:>5.2f} | {wins:>5} | {np.mean(rois):>8.1f} | {np.median(rois):>8.1f} | {np.mean(mdds):>7.1f} | {np.median(mdds):>7.1f} | {np.mean(nets):>11,.0f} | {np.median(nets):>11,.0f} | {wins}/{n_pairs}')
    # per-pair best-g summary
    print('\nPer-pair: g* = argmax(roi) среди grid, g_comp_win = есть ли g где comp roi > base_roi')
    print(f'{"pair":>8} | {"base_roi":>8} | {"base_mdd":>7} | {"g*":>5} | {"roi(g*)":>8} | {"mdd(g*)":>7} | {"best_vs_base":>12}')
    wins_total = 0
    for d in rows:
        grid = d['grid']
        best = max(grid, key=lambda x: x['roi'])
        br = d.get('base_roi')
        win = 'WIN' if br is not None and best['roi'] > br else 'LOSS'
        if win == 'WIN':
            wins_total += 1
        print(f'{d["pair"]:>8} | {br:>8.1f} | {d.get("base_mdd", 0):>7.1f} | {best["g"]:>5.2f} | {best["roi"]:>8.1f} | {best["mdd"]:>7.1f} | {win}')
    print(f'\nBest-g beats base in {wins_total}/{len(rows)} pairs')

if __name__ == '__main__':
    main()
