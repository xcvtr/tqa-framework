#!/usr/bin/env python3
"""Проверка A: guard сравнивает equity брокера с eq_full (реализованный+MTM), не с eq_model."""
import sys, json, tempfile, os
from types import SimpleNamespace
sys.path.insert(0, '/home/user/projects/tqa-f')
sys.path.insert(0, '/home/user/projects/tqa-f/strategies/fibretr')
import main as M

class Ex:
    def get_account_balance(self): return 2400.02

eng = SimpleNamespace(eq_full=2400.02, eq_model=2385.05, dd_mult=1.0)
p = tempfile.mktemp(suffix='.json')
cfg = {'daily_stop_pct': 0, 'diff_halt_usd': 50, 'dd_prot': 0.12}
M._guard(eng, Ex(), cfg, p)
st = json.load(open(p))
print('diff0 =', st.get('diff0'), 'halted =', st.get('halted'))
assert abs(st['diff0']) < 1e-6, 'guard всё ещё считает diff от eq_model'
assert not st.get('halted'), 'ложный HALT'
os.remove(p); print('OK: diff считается от eq_full, ложного HALT нет')
