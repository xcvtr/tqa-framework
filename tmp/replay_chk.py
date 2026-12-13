
import os,sys
sys.path.insert(0,'/home/user/projects/tqa-f')
from strategies.fibretr.run_fibretr_live import LiveEngine, load_cfg
from strategies.trend_sma.data_provider import load_ticker_bars as lb
pg={"host":os.environ.get("FOREX_PG_HOST"),"port":os.environ.get("FOREX_PG_PORT"),
    "dbname":os.environ.get("FOREX_PG_NAME"),"user":os.environ.get("FOREX_PG_USER"),
    "password":os.environ.get("FOREX_PG_PASS")}
cfg=load_cfg(pg=pg or None)
pairs=[p.strip() for p in str(cfg.get("pairs","")).split(",") if p.strip()]
eng=LiveEngine(cfg); eng.start_ts=None
eng.load_history(lb,pairs,"2026-11-01")
print("SUMMARY",eng.summary())
print("spnl",eng.spnl)
f=eng._fibo_trades(); g=eng._grid_trades()
print("fibo trades",len(f),"valid(tx>te)",sum(1 for t in f if t[3]>t[2]))
print("grid trades",len(g),"valid",sum(1 for t in g if t[3]>t[2]))
print("desired",len(eng.desired))
