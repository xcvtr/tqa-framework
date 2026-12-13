
import sys, datetime as dt
sys.path.insert(0,'/home/user/projects/tqa-f'); sys.path.insert(0,'/home/user/projects/tqa-f/research/h6-fibretr')
import fibretr_mtm_amp as FB
U=dt.timezone.utc
full=FB.load_ticker_bars('gbpchf','2026-11-03','2026-12-03')
def ev_upto(ts):
    bars=[b for b in full if int(b['ts'].replace(tzinfo=U).timestamp())<=ts]
    b15=FB.resample(bars)
    return [(e[1],e[2],e[3],e[4],e[7]) for e in FB.make_events('gbpchf',b15)]
for cut in ['2026-12-03 09:00','2026-12-03 09:15','2026-12-03 09:30','2026-12-03 09:45','2026-12-03 10:00','2026-12-03 12:00','2026-12-03 16:30']:
    ts=int(dt.datetime.strptime(cut,'%Y-%m-%d %H:%M').replace(tzinfo=U).timestamp())
    ev=[x for x in ev_upto(ts) if x[0]>=int(dt.datetime(2026,12,3,7,tzinfo=U).timestamp())]
    print('CUT',cut,'n_after07',len(ev))
    for x in ev: print('   ',dt.datetime.utcfromtimestamp(x[0]).strftime('%d %H:%M'),'->',dt.datetime.utcfromtimestamp(x[1]).strftime('%d %H:%M'),x[4],'en %.5f st %.5f'%(x[2],x[3]))
