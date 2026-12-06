#!/usr/bin/env python3
"""Проверка B: модель считает MTM от факт. цены входа брокера, а не от модельной.
Ничего не пишет в БД; работает на одной паре/окне."""
import os, sys
sys.path.insert(0, '/home/user/projects/tqa-f')
sys.path.insert(0, '/home/user/projects/tqa-f/research/h6-fibretr')
sys.path.insert(0, '/home/user/projects/tqa-f/strategies/fibretr')
import fibretr_mtm_amp as FB
from run_fibretr_live import LiveEngine, load_cfg

cfg = load_cfg(pg=None)
cfg['pairs'] = 'eurusd,gbpusd,usdjpy,gbpjpy'
eng = LiveEngine(cfg)
raw = {}
for p in cfg['pairs'].split(','):
    try:
        raw[p] = FB.load_ticker_bars(p, '2026-10-01', '2026-12-06')
    except Exception:
        continue
eng.load_batch(raw)
trades = eng._fibo_trades() + eng._grid_trades()

# ищем последний бар, на котором есть открытые позиции
eng._fill_px = {}
for k in (0, 100, 200, 400, 800, 1200):
    sub = {p: (bars[:-k] if k else bars) for p, bars in raw.items()}
    eng.load_batch(sub)
    tr = eng._fibo_trades() + eng._grid_trades()
    eng._run_mtm(tr)
    if eng.desired:
        trades = tr
        print(f"срез -{k} баров: открыто {len(eng.desired)}")
        break
else:
    print("нет открытых позиций ни в одном окне"); raise SystemExit(1)

eng._fill_px = {}
eng._run_mtm(trades)
base_mtm = dict(eng.mtm); base_full = eng.eq_full
print(f"без фила: mtm={base_mtm} eq_full={base_full:.4f} n_open={len(eng.desired)}")
if not eng.desired:
    print("нет открытых позиций — тест не показателен"); raise SystemExit(1)

# сдвигаем цену входа на 10 пунктов против позиции -> MTM обязан измениться
s, pair, short, nom, en = eng.desired[0]
px = en * (1 + (0.001 if short else -0.001))
eng._fill_px = {(pair, "SHORT" if short else "LONG"): px}
eng._fill_eid = {}
eng._run_mtm(trades)
print(f"с филом {pair} {short=} model_en={en:.5f} fill={px:.5f}: mtm={eng.mtm} eq_full={eng.eq_full:.4f}")
d = eng.mtm['fibo'] - base_mtm['fibo']
print(f"Δmtm={d:+.2f} (ожидаем ≈ {nom * 0.001:+.2f})")
assert abs(d) > 0.01, "фил не применился"
assert abs(abs(d) - nom * 0.001) < max(0.05, nom * 0.001 * 0.02), "величина не сходится"
# eid/desired должны остаться на модельной цене
assert eng.desired[0][4] == en, "desired уехал на фил — eid дрейфует (cp.014)"
print("OK: MTM от фила, desired/eid на модельной цене")
