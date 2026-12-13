import os,sys,io,contextlib
os.environ.setdefault('SLIP','0.0001'); os.environ.setdefault('REINV','1.0'); os.environ.setdefault('CAP','20.0')
os.environ.setdefault('PRIO','fibo'); os.environ['TRAILK']='0.25'; os.environ['TRAILACT']='0.5'; os.environ.setdefault('PRES_YEAR','2025')
sys.path.insert(0,'/home/user/projects/tqa-f'); sys.path.insert(0,'/home/user/projects/tqa-f/research/h6-fibretr')
sys.path.insert(0,'/home/user/projects/tqa-f/strategies/fibretr')
import portfolio_backtest as PB
PB.run(0.0028, 0.0014)
