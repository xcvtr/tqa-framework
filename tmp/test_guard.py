import sys, os, json, tempfile
sys.path.insert(0, "/home/user/projects/tqa-f")
from strategies.fibretr.main import _guard


class Ex:
    def __init__(self, eq): self.eq = eq
    def get_account_balance(self): return self.eq


class Eng:
    def __init__(self, eqm=0): self.eq_model = eqm; self.desired = [("fibo", "eurusd", 0, 100, 1.0)]


p = os.path.join(tempfile.mkdtemp(), ".halt")
cfg = {"daily_stop_pct": 0.06, "diff_halt_usd": 15.0}

print("1 open=2400 eq=2390 -> halt?", _guard(Eng(), Ex(2390), cfg, p), "desired", Eng().desired and "kept")
e = Eng(); print("   desired after:", e.desired, _guard(e, Ex(2390), cfg, p))
print("2 eq=2255 (open 2400, -6.04%) -> halt?", end=" ")
e = Eng(); print(_guard(e, Ex(2255), cfg, p), "desired", e.desired)
print("3 same day eq back to 2400 -> still halted?", end=" ")
e = Eng(); print(_guard(e, Ex(2400), cfg, p), "desired", e.desired)
print("4 diff: model 2400 vs broker 2380 (>15) -> halt?", end=" ")
e = Eng(2400); print(_guard(e, Ex(2380), cfg, p), "desired", e.desired)
print("state:", json.load(open(p)))
# новый день
st = json.load(open(p)); st["day"] = "2000-01-01"; json.dump(st, open(p, "w"))
e = Eng(); print("5 new day, eq=2399 -> halt?", _guard(e, Ex(2399), cfg, p), "desired", e.desired)
print("6 пороги выключены -> halt?", _guard(Eng(), Ex(1000), {"daily_stop_pct": 0, "diff_halt_usd": 0}, p))
