#!/usr/bin/env python3
"""H6-fibretr — паритет порта (CH forex.bars) с эталоном H6 (parquet, сдвинутая TZ).

Паритет БАЙ-В-БАЙ невозможен и не требуется: эталон считался на parquet с
метками времени в его собственной системе координат (parquet = CH_true_utc + 3ч,
плюс эталонный +2ч CUTOVER-сдвиг), а порт обязан работать в каноне tqa-f:
CH forex.bars, истинный UTC (data_provider), сессии 0–8/8–13/13–22.
Поэтому сравниваем КАЧЕСТВЕННО: та же механика на канонических данных даёт тот же
класс результата (mean>0, cross>=7, t>=3.5, baseline мёртв, OOS положительный).

Usage:
    PYTHONPATH=. python3 scripts/fibretr_parity.py --start 2019-01-01 --end 2026-12-31
"""
import argparse
import csv
import json
import os
import sys

sys.path.insert(0, '/home/user/projects/tqa-f')


def parse_args():
    ap = argparse.ArgumentParser()
    ap.add_argument('--start', required=True)
    ap.add_argument('--end', required=True)
    return ap.parse_args()


def main():
    args = parse_args()
    anchors_path = '/home/user/tmp/h6_fibretr/anchors.csv'
    summary_path = f'/home/user/projects/tqa-f/results/fibretr_summary_{args.start}_{args.end}.json'
    out_path = f'/home/user/projects/tqa-f/results/fibretr_parity_{args.start}_{args.end}.txt'

    lines = [f'H6-FIBRETR PARITY (порт на CH)  start={args.start} end={args.end}',
             f'anchors: {anchors_path}', f'summary: {summary_path}', '']

    if not os.path.exists(summary_path):
        lines.append(f'FAIL: нет summary {summary_path}')
        open(out_path, 'w').write('\n'.join(lines) + '\n')
        print('\n'.join(lines))
        return

    s = json.load(open(summary_path))
    full, base, train, oos = s.get('full'), s.get('base'), s.get('train'), s.get('oos')

    # эталон (лучшее комбо X=70 both L=5)
    ref = None
    with open(anchors_path) as f:
        for r in csv.DictReader(f):
            if r['X'] == '70' and r['entry'] == 'both' and r['L'] == '5':
                ref = r
                break

    lines.append('=== ЭТАЛОН H6 (X=70, both, L=5, rat>=4, parquet+сдвинутая TZ) ===')
    if ref:
        lines.append(f"  n={ref['n']} mean={ref['mean']} t={ref['t']} wr={ref['wr']} "
                     f"cross={ref['cross']} oos_mean={ref['oos_mean']} oos_t={ref['oos_t']} "
                     f"train_mean={ref['train_mean']}")
    else:
        lines.append('  (не найден в anchors.csv)')
    lines.append(f'  baseline: mean={ref["mean"] if ref else "?"} (эталонный BASE: n=79448 mean=-6.56 t=-1.83 cross=1)')

    lines.append('')
    lines.append('=== ПОРТ НА CH (истинный UTC, сессии 0-8/8-13/13-22) ===')
    lines.append(f"  full:   n={full['n']} mean={full['mean']:.3f} t={full['t']:.2f} "
                 f"wr={full['wr']:.3f} cross={full['cross']} net_pct={full['net_pct']:.1f}")
    lines.append(f"  base:   n={base['n']} mean={base['mean']:.3f} t={base['t']:.2f} "
                 f"wr={base['wr']:.3f} cross={base['cross']}")
    if train:
        lines.append(f"  train:  n={train['n']} mean={train['mean']:.3f} t={train['t']:.2f} "
                     f"cross={train['cross']} net_pct={train['net_pct']:.1f}")
    if oos:
        lines.append(f"  oos:    n={oos['n']} mean={oos['mean']:.3f} t={oos['t']:.2f} "
                     f"cross={oos['cross']} net_pct={oos['net_pct']:.1f}")
    lines.append('  by_year: ' + json.dumps({k: round(v, 1) for k, v in sorted(s.get('by_year', {}).items())}))
    lines.append('  by_pair: ' + json.dumps({k: round(v, 3) for k, v in sorted(s.get('by_pair', {}).items())}))
    lines.append('')

    # ── Вердикт паритета (качественный) ──
    checks = []
    if full and full['n'] > 0:
        checks.append(('full mean > 0 (порт даёт плюс)', full['mean'] > 0))
        checks.append(('full cross >= 7 (большинство пар плюс)', full['cross'] >= 7))
        checks.append(('full t >= 3.5 (значимо по кластерам)', full['t'] >= 3.5))
        checks.append(('base mean < 0 (baseline мёртв, как в эталоне)', base['mean'] < 0))
        if oos:
            checks.append(('oos mean > 0', oos['mean'] > 0))
    else:
        checks.append(('есть сделки', False))

    ok = all(v for _, v in checks)
    for name, v in checks:
        lines.append(f'  [{"PASS" if v else "FAIL"}] {name}')
    lines.append('')
    lines.append('PARITY: ' + ('PASS' if ok else 'FAIL'))
    lines.append('NB: бай-в-бай паритет с эталоном H6 невозможен (разные системы времени),')
    lines.append('сравниваем класс результата той же механики на канонических данных CH.')

    open(out_path, 'w').write('\n'.join(lines) + '\n')
    print('\n'.join(lines))


if __name__ == '__main__':
    main()
