import os,sys
os.environ.setdefault('PRES_YEAR','2026')
sys.path.insert(0,'/home/user/projects/tqa-f')
sys.path.insert(0,'/home/user/projects/tqa-f/research/h6-fibretr')
sys.path.insert(0,'/home/user/projects/tqa-f/strategies/fibretr')
os.environ.setdefault('SLIP','0.0001')
import fibretr_mtm_amp as FB
from run_fibretr_live import LiveEngine, load_cfg
import portfolio_backtest as PB
cfg=load_cfg(pg=None); cfg['START']=FB.START; cfg['LEV']=FB.LEV
PAIRS=cfg['pairs'].split(',')
eng=LiveEngine(cfg); raw={}
for p in PAIRS:
    try: raw[p]=FB.load_ticker_bars(p,'2026-01-01','2026-12-31')
    except Exception: continue
eng.load_batch(raw)
lf=eng._fibo_trades(); lg=eng._grid_trades()
print('ENG fibo',len(lf),'grid',len(lg),'pairs',len(raw))
os.environ['PRES_PAIRS']=cfg['pairs']
f=PB.fibo_trades_unified(); g=PB.grid_trades_unified()
print('REF fibo',len(f),'grid',len(g))
