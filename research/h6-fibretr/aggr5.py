#!/usr/bin/env python3
"""Агрегат ptrades5/*.json — честные метрики по всему юнивёрсу (115 пар).

base = первичная честная конфигурация (фикс. ноционал, без реинвеста).
capital = max(MDD_abs/0.15, peak_open * margin_pos) — реально требуемый капитал.
metric = CAGR (нет пуха profit/50k). cap_bound = g==leverage (MDD не подгонка).
"""
import json, glob, os

D = '/home/user/projects/tqa-f/research/h6-fibretr/ptrades5'
rows = []
for f in glob.glob(f'{D}/*.json'):
    tk = os.path.basename(f)[:-5]
    r = json.load(open(f))
    rows.append(r)

def g(x): return x['cagr'] * 100 if x else None
def cap(x): return x['capital_rub'] if x else 0

# base по юнивёрсу
base_cagr = [(r['pair'], g(r.get('base')), r.get('base')) for r in rows]
profitable = [t for t in base_cagr if t[1] is not None and t[1] > 0]
print(f"пар всего (json): {len(rows)}")
print(f"только 2 не покрыто (нет в CH?): {len([t for t in base_cagr if t[1] is None])}")
sorted_by_cagr = sorted([t for t in base_cagr if t[1] is not None], key=lambda x: -x[1])
print(f"\n=== TOP-15 base по CAGR (честно) ===")
for tk, cagr, cfg in sorted_by_cagr[:15]:
    print(f"  {tk:8s} CAGR={cagr:7.1f}%  MDD={cfg['mdd_pct']:5.2f}% g={cfg['g_opt']:5.1f} capbound={cfg['cap_bound']} cap={cap(cfg):,.0f} peak_open={cfg['peak_open']:.0f}")
print(f"\n=== про profitable / медианы base ===")
import statistics as st
cags = [t[1] for t in base_cagr if t[1] is not None]
print(f"  доходных (CAGR>0): {len(profitable)}/{len(cags)}  med CAGR={st.median(cags):.1f}%  mean={st.mean(cags):.1f}%")

print("\n=== cap-bound (MDD НЕ подгонка, кап плеча) ===")
cb = [r['pair'] for r in rows if r.get('base') and r['base']['cap_bound']]
print(f"  {len(cb)} пар: {','.join(cb)}")

print("\n=== pyr vs base (после фикса) ===")
deltas = []
for r in rows:
    b, p = r.get('base'), r.get('pyr')
    if b and p:
        d = g(p) - g(b)
        deltas.append((r['pair'], d, g(b), g(p), b['mdd_pct'], p['mdd_pct']))
srt = sorted(deltas, key=lambda x: -x[1])
print(f"  pyr улучшает base у {len([d for d in deltas if d[1]>0])}/{len(deltas)}  med delta={st.median([d[1] for d in deltas]):.1f}pp")
print("  топ deltas:")
for tk, d, gb, gp, mb, mp in srt[:8]:
    print(f"    {tk:8s} base={gb:6.1f}%  pyr={gp:6.1f}%  Δ={d:+6.1f}pp  MDD_base={mb:.2f}% / pyr={mp:.2f}%")

# суммарный требуемый капитал если держать все пары параллельно (эвристика: сумма пиков)
tot = sum(cap(r.get('base')) for r in rows)
print(f"\n  Σ capital (base, все пары, наивно): {tot:,.0f} руб")
