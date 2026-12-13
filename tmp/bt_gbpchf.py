
import sys, datetime as dt
sys.path.insert(0,'/home/user/projects/tqa-f'); sys.path.insert(0,'/home/user/projects/tqa-f/research/h6-fibretr')
import fibretr_mtm_amp as FB
b=FB.load_ticker_bars('gbpchf','2026-11-03','2026-12-03')
print("bars",len(b),"last",b[-1]['ts'])
b15=FB.resample(b)
ev=[e for e in FB.make_events('gbpchf',b15) if e[1]>=int(dt.datetime(2026,12,3,7,tzinfo=dt.timezone.utc).timestamp())]
for e in ev[:8]:
    print(dt.datetime.utcfromtimestamp(e[1]).strftime('%H:%M'),'->',dt.datetime.utcfromtimestamp(e[2]).strftime('%d %H:%M'),'side',e[7],'en %.5f st %.5f'%(e[3],e[4]))
