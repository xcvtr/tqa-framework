import os, sys, time, types
os.environ.setdefault("FOREX_PG_HOST", "10.0.0.64"); os.environ.setdefault("FOREX_PG_NAME", "forex")
os.environ.setdefault("FOREX_PG_PORT", "5432"); os.environ.setdefault("FOREX_PG_USER", "postgres")
sys.path.insert(0, "/home/user/projects/tqa-f"); sys.path.insert(0, "/home/user/projects/tqa-f/research/h6-fibretr")
sys.path.insert(0, "/home/user/projects/tqa-f/strategies/fibretr")
import run_fibretr_live as R
cfg = R.load_cfg(pg=None); cfg["START"] = R.FB.START; cfg["LEV"] = R.FB.LEV

eng = R.LiveEngine(cfg)
eng.eq_full = 2500.0; eng.eq_model = 2500.0
print("equity() без брокера ->", eng.equity(), "| с брокером ->", (setattr(eng, "eq_broker", 2416.90), eng.equity())[1])

# desired: одна монета, синтетический eid
eng.desired = [("fibo", "eurusd", True, 10000.0, 1.09119)]
eid = R._eid("fibo", "eurusd", True, 1.09119)
k = ("eurusd", "SHORT", eid)

class P:
    symbol="eurusd"; direction="SHORT"; id=eid; quantity=0.10; ticket=555; entry_price=1.08939
class Ex:
    def __init__(self, pos): self.pos=pos; self.ops=[]
    def get_positions(self): return self.pos
    def open_position(self, sig, lot): self.ops.append(("open", lot))
    def close_position(self, p): self.ops.append(("close", p.quantity))

# 1) фил есть -> drift лог, ничего не открываем
ex = Ex([P()]); print("A:", eng.sync(ex, log=True), "ops=", ex.ops)

# 2) сигнал ушёл 2 часа назад, тикета нет -> REJECT, из want уходит, ордер не шлём
eng2 = R.LiveEngine(cfg); eng2.desired = [("fibo", "chfjpy", True, 6000.0, 189.85031)]
eid2 = R._eid("fibo", "chfjpy", True, 189.85031)
k2 = ("chfjpy", "SHORT", eid2)
eng2._sent = {k2: 0.06}; eng2.desired = [("fibo", "chfjpy", True, 6000.0, 189.85031)]; eng2._sent_ts = {k2: time.time() - 7200}
ex2 = Ex([]); print("B:", eng2.sync(ex2, log=True), "ops=", ex2.ops, "reject=", eng2._reject)

# 3) свежий сигнал (60 c) -> не режем, ждём мост
eng3 = R.LiveEngine(cfg); eng3.desired = [("fibo", "chfjpy", True, 6000.0, 189.85031)]
eng3._sent = {k2: 0.06}; eng3._sent_ts = {k2: time.time() - 60}
ex3 = Ex([]); print("C:", eng3.sync(ex3, log=True), "ops=", ex3.ops, "reject=", eng3._reject)
print("SUMMARY:", eng.summary())
