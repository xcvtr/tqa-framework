
import os, sys, datetime as dt
sys.path.insert(0,'/home/user/projects/tqa-f'); sys.path.insert(0,'/home/user/projects/tqa-f/research/h6-fibretr')
os.environ['FOREX_ROLL_DAYS']='30'
from strategies.fibretr.run_fibretr_live import LiveEngine, load_cfg
import fibretr_mtm_amp as FB

T0=int(dt.datetime(2026,12,3,8,0,tzinfo=dt.timezone.utc).timestamp())
T1=int(dt.datetime(2026,12,3,16,31,tzinfo=dt.timezone.utc).timestamp())
cfg=load_cfg(pg=None)
eng=LiveEngine(cfg)
eng.start_ts=T0
eng.eq_offset=-44.23          # баланс брокера на 08:00 UTC (2355.77) - START 2400
eng.reset(); eng.start_ts=T0; eng.eq_offset=-44.23
bars={}
for p in eng.pairs:
    b=FB.load_ticker_bars(p,'2026-11-03','2026-12-03')
    bars[p]=[dict(x) for x in b]
eng.load_batch(bars)
eng.recompute()
print("SUMMARY", eng.summary())
tr=[t for t in eng._fibo_trades()+eng._grid_trades() if T0<=t[2]<T1]
print("N trades in window", len(tr))
for t in sorted(tr,key=lambda x:x[2]):
    print(dt.datetime.utcfromtimestamp(t[2]).strftime('%H:%M'), t[0], t[1], 'SHORT' if t[7] else 'LONG', 'en=%.5f st=%.5f'%(t[4],t[5]), 'exit=%s'%(dt.datetime.utcfromtimestamp(t[3]).strftime('%H:%M') if t[3] else ''))
print("desired", len(eng.desired))
for d in eng.desired: print(" D",d)
