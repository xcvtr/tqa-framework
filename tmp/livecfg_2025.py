import os,sys
os.environ.update(SLIP='0.0001',REINV='1.0',CAP='20.0',PRIO='fibo',PRES_YEAR='2025',
 TRAILK='0.25',TRAILACT='0.4',DDPROT='0.12',DDMAX='0.2',DDFLOOR='0.3',MAXLEV='15')
sys.path.insert(0,'/home/user/projects/tqa-f'); sys.path.insert(0,'/home/user/projects/tqa-f/research/h6-fibretr')
import fibretr_mtm_amp as FB
FB.START=2400.0; FB.LEV=40.0
import portfolio_backtest as PB
PB.START=2400.0; PB.LEV=40.0
PB.run(0.0125,0.00625)
