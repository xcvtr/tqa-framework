
import sys, datetime as dt
sys.path.insert(0,'/home/user/projects/tqa-f'); sys.path.insert(0,'/home/user/projects/tqa-f/research/h6-fibretr')
import fibretr_mtm_amp as FB
U=dt.timezone.utc
b=FB.load_ticker_bars('gbpchf','2026-11-03','2026-12-03')
b15=FB.resample(b)
x=b15[-1]['ts']
print("type",type(x),"val",x)
print("naive .timestamp ->",dt.datetime.utcfromtimestamp(int(x.timestamp())),"| true utc ->",x.replace(tzinfo=U))
ev=FB.make_events('gbpchf',b15)
print("n events",len(ev))
bad=[e for e in ev if e[2]>=e[3]]
print("exit<=entry:",len(bad))
for e in ev[-6:]:
    print(" en_ts",dt.datetime.utcfromtimestamp(e[1]),"ex_ts",dt.datetime.utcfromtimestamp(e[2]),e[7],e[3],e[4])
