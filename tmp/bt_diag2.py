
import sys, datetime as dt
sys.path.insert(0,'/home/user/projects/tqa-f'); sys.path.insert(0,'/home/user/projects/tqa-f/research/h6-fibretr')
import fibretr_mtm_amp as FB
from strategies.fibretr.detect import detect, session_end
U=dt.timezone.utc
full=FB.load_ticker_bars('gbpchf','2026-11-03','2026-12-03')
def show(cut):
    ts=int(dt.datetime.strptime(cut,'%Y-%m-%d %H:%M').replace(tzinfo=U).timestamp())
    bars=[b for b in full if int(b['ts'].replace(tzinfo=U).timestamp())<=ts]
    b15=FB.resample(bars)
    print('== CUT',cut,'m15',len(b15),'last',b15[-1]['ts'])
    for e in detect(b15,{'X':70,'entry':'both','L':5,'rat':4.0,'atr_n':14}):
        t=e['idx_impulse']; tts=b15[t]['ts']
        if tts < dt.datetime(2026,12,3,7): continue
        print('   t=%d %s %s hh=%.5f ll=%.5f lvl=%.5f brk=%.5f move=%.5f atr=%.5f'%(t,tts.strftime('%d %H:%M'),e['direction'],e['hh'],e['ll'],e['level_limit'],e['level_break'],e['move'],e['atr']))
show('2026-12-03 09:30'); show('2026-12-03 16:30')
