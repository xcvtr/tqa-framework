#!/usr/bin/env python3
"""Сводная таблица ISO vs PORT для pyr×comp на h6-fibretr.
Читает ampl_comp_pyr/*.json, считает eff=(net/start)/MDD, пишет
results_iso_port.json рядом со скриптом ampl_comp_port.py."""
import json, glob

HERE = '/home/user/projects/tqa-f/research/h6-fibretr'
DD_LIMIT = 20.0
start = 41 * 250000
files = sorted(glob.glob(HERE + '/ampl_comp_pyr/*.json'))

rows = []
for f in files:
    d = json.load(open(f))
    g = d['comp_g']; add = d['add_scale']; nlv = d['n_levels']
    iso = d['iso_agg']; port = d['port_agg']
    comb = f"nlv{nlv}_add{add}"
    def eff(net, mdd):
        return (net / start) / mdd if mdd > 0 else float('inf')
    rows.append({'combo': comb, 'g': g, 'nlv': nlv, 'add': add,
        'iso': {'net_rub': iso['net'], 'net_x': iso['net'] / start, 'mdd': iso.get('mdd_pct'),
                'eff': eff(iso['net'], iso['mdd_pct']) if (iso.get('mdd_pct') or 99) <= DD_LIMIT else None},
        'port': {'net_rub': port['net'], 'net_x': port['net'] / start, 'mdd': port.get('mdd_pct'),
                 'eff': eff(port['net'], port['mdd_pct']) if (port.get('mdd_pct') or 99) <= DD_LIMIT else None}})
rows.sort(key=lambda r: (r['g'], r['combo']))

best_iso = max((r for r in rows if r['iso']['eff'] is not None), key=lambda r: r['iso']['eff'], default=None)
best_port = max((r for r in rows if r['port']['eff'] is not None), key=lambda r: r['port']['eff'], default=None)

json.dump({'start_total': start, 'rows': rows,
           'best_iso_dd20': best_iso, 'best_port_dd20': best_port},
          open(HERE + '/results_iso_port.json', 'w'), ensure_ascii=False, indent=1)

def e(v): return f"{v:.2f}" if v is not None else "—"
print(f"{'g':>5}{'combo':>12} | {'ISO_net(x)':>10}{'ISO_MDD':>8}{'ISO_eff':>8} | {'PORT_net(x)':>10}{'PORT_MDD':>9}{'PORT_eff':>9}")
for r in rows:
    print(f"{r['g']:>5}{r['combo']:>12} | {r['iso']['net_x']:>10.1f}{r['iso']['mdd']:>7.1f}%{e(r['iso']['eff']):>8}"
          f" | {r['port']['net_x']:>10.1f}{r['port']['mdd']:>7.2f}%{e(r['port']['eff']):>9}")
print('BEST_ISO dd<=20:', tuple((best_iso['combo'], best_iso['g'], round(best_iso['iso']['eff'], 2))) if best_iso else 'NONE')
print('BEST_PORT dd<=20:', tuple((best_port['combo'], best_port['g'], round(best_port['port']['eff'], 2))) if best_port else 'NONE')

if best_port:
    for f in files:
        d = json.load(open(f))
        if d['comp_g'] == best_port['g'] and d['n_levels'] == best_port['nlv'] and d['add_scale'] == best_port['add']:
            pm = d['port_agg'].get('per_pair_mdd', [])
            if pm:
                gmd = best_port['port']['mdd']
                print(f"PORT sanity: max(per_pair_mdd)={max(pm):.2f}% vs global_mdd={gmd:.2f}%  "
                      f"(max_per_pair>=global OK={max(pm) >= gmd})")
            break