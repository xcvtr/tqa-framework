
import os,sys
sys.path.insert(0,"/home/user/projects/tqa-f"); sys.path.insert(0,"/home/user/projects/tqa-f/strategies/fibretr")
import run_fibretr_live as RL
from tqa_f.connector.exchange_mt5 import ExchangeMT5
import yaml,psycopg2
c=psycopg2.connect(host="10.0.0.64",port=5432,dbname="forex",user="postgres")
cur=c.cursor(); cur.execute("select yaml from shared.strategies where name='fibretr' and version='live'")
cfg=yaml.safe_load(cur.fetchone()[0])
ex=ExchangeMT5()
eng=RL.LiveEngine(ex, cfg)
eng.start_ts=1796284800
eng.load_history(400000, None, "2026-01-01")
print("desired n=",len(eng.desired))
want={}
for strat,pair,short,nom,en in eng.desired:
    k=(pair,"SHORT" if short else "LONG",RL._eid(strat,pair,short,en))
    want[k]=round(want.get(k,0)+nom/100000,2)
print("WANT",want)
fact={}
for p in ex.get_positions():
    k=(p.symbol.lower(),p.direction,p.id or "")
    fact[k]=round(fact.get(k,0)+p.quantity,2)
print("FACT",fact)
