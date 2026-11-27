#!/usr/bin/env python3
"""Сравнительная таблица ISO vs PORT для комбо pyr×comp (41 пара)."""
import json, os, re

HERE = '/home/user/projects/tqa-f/research/h6-fibretr'
START_TOTAL = 41 * 250_000  # n_pairs * BASE_CAP

# Читаем все 12 комбо из лога sweep3
combos = []
with open(os.path.join(HERE, 'sweep3.log')) as f:
    for line in f:
        line = line.strip()
        if not line or not line.startswith('combo'):
            continue
        m = re.match(
            r'combo step=(\S+) nlv=(\d+) add=([\d.]+) g=([\d.e-]+) '
            r'iso_net=([\d,e]+) iso_mdd=([\d.e]+) '
            r'port_net=([\d,e]+) port_mdd=([\d.e]+)',
            line
        )
        if not m:
            continue
        step = float(m.group(1))
        nlv = int(m.group(2))
        add = float(m.group(3))
        g = float(m.group(4))
        iso_net = float(m.group(5).replace(',', ''))
        iso_mdd = float(m.group(6))
        port_net = float(m.group(7).replace(',', ''))
        port_mdd = float(m.group(8))
        combos.append({
            'step': step, 'nlv': nlv, 'add': add, 'g': g,
            'iso_net': iso_net, 'iso_mdd': iso_mdd,
            'port_net': port_net, 'port_mdd': port_mdd
        })

# eff = (net/старт)/MDD  — ROI на единицу просадки (%)
START = START_TOTAL

results = []
for c in combos:
    port_eff = (c['port_net'] / START) / (c['port_mdd'] / 100.0) if c['port_mdd'] > 0 else None
    iso_eff  = (c['iso_net']  / START) / (c['iso_mdd']  / 100.0) if c['iso_mdd']  > 0 else None
    port_ok  = c['port_mdd']  <= 20.0
    iso_ok   = c['iso_mdd']   <= 20.0
    results.append({
        'step': c['step'],
        'nlv': c['nlv'],
        'add': c['add'],
        'g': c['g'],
        'iso_net': c['iso_net'],
        'iso_mdd': c['iso_mdd'],
        'port_net': c['port_net'],
        'port_mdd': c['port_mdd'],
        'iso_eff': iso_eff,
        'port_eff': port_eff,
        'iso_dd_ok': iso_ok,
        'port_dd_ok': port_ok
    })

# Лучший при DD≤20%
best_port = None
best_iso  = None
for r in results:
    if r['port_dd_ok']:
        if best_port is None or r['port_eff'] > best_port['port_eff']:
            best_port = r
    if r['iso_dd_ok']:
        if best_iso is None or r['iso_eff'] > best_iso['iso_eff']:
            best_iso = r

# Формируем итоговую таблицу
table = []
for r in results:
    table.append({
        'combo': f"step={int(r['step'])} nlv={r['nlv']} add={r['add']} g={r['g']:.2f}",
        'g': r['g'],
        'ISO_net': r['iso_net'],
        'ISO_MDD': r['iso_mdd'],
        'ISO_eff': r['iso_eff'],
        'PORT_net': r['port_net'],
        'PORT_MDD': r['port_mdd'],
        'PORT_eff': r['port_eff'],
        'ISO_DD≤20%': r['iso_dd_ok'],
        'PORT_DD≤20%': r['port_dd_ok']
    })

# Сохраняем
out_path = os.path.join(HERE, 'results.json')
with open(out_path, 'w') as f:
    json.dump({'table': table, 'best_iso': best_iso, 'best_port': best_port, 'start_total': START}, f,
              ensure_ascii=False, indent=2)

print(f"Saved results to {out_path}")
print(f"Best PORT DD≤20%: {best_port['combo'] if best_port else 'NONE'} eff={best_port['port_eff'] if best_port else 'N/A'}")
print(f"Best ISO DD≤20%:  {best_iso['combo'] if best_iso else 'NONE'} eff={best_iso['iso_eff'] if best_iso else 'N/A'}")