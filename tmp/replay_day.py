
import os,sys,datetime as dt
sys.path.insert(0,'/home/user/projects/tqa-f')
from strategies.fibretr.run_fibretr_live import LiveEngine, load_cfg, _ts_of
from strategies.trend_sma.data_provider import load_ticker_bars as lb
pg={"host":os.environ.get("FOREX_PG_HOST"),"port":os.environ.get("FOREX_PG_PORT"),"dbname":os.environ.get("FOREX_PG_NAME"),"user":os.environ.get("FOREX_PG_USER"),"password":os.environ.get("FOREX_PG_PASS")}
cfg=load_cfg(pg=pg or None); pairs=[p.strip() for p in str(cfg.get("pairs","")).split(",") if p.strip()]
eng=LiveEngine(cfg); eng.start_ts=None; eng.load_history(lb,pairs,"2026-11-01")
U=dt.timezone.utc
T0=int(dt.datetime(2026,12,3,8,0,tzinfo=U).timestamp()); T1=int(dt.datetime(2026,12,3,16,31,tzinfo=U).timestamp())
tr=eng._fibo_trades()+eng._grid_trades()
print("window trades:")
for t in sorted(tr,key=lambda x:x[2]):
    if T0<=t[2]<=T1:
        print(" ",dt.datetime.fromtimestamp(t[2],U).strftime("%H:%M"),t[1],"SHORT" if t[7] else "LONG","en %.5f st %.5f"%(t[4],t[5]),"exit",dt.datetime.fromtimestamp(t[3],U).strftime("%H:%M"))
print("SUMMARY",eng.summary())
