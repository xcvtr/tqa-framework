#!/usr/bin/env python3
"""MTM для h6-fibretr-M15 (вход в продолжение после отката) с УСИЛИТЕЛЯМИ.

База — копия fibretr_mtm_sweep2.py (сайзинг по стоп-дистанции, полное ГО, LEV,
MTM по M1-гриду). Добавлены усилители (по умолчанию ВЫКЛЮЧЕНЫ — дают те же
цифры, что и база):

  АМПЛИФАЙЕРЫ (через env, '0'/'1' или число):
    AMP_COMPOUND  = 1   компаунд/реинвест: nom = eq*RISK/sd  (от тек. equity, не фикс. START)
    AMP_PYR_STEP  = 0.0 profit-distance пирамидинг: шаг хода в пользу цены (в долях от en),
                        каждый раз когда цена пробила en*(1+k*step) (long) — добавляется
                        SUB-позици�� номиналом AMP_PYR_FRAC от базовой, свой стоп = базовый.
                        k>=1, лимит AMP_PYR_MAX.
    AMP_PYR_FRAC  = 1.0  номинал каждой пирамидной добавки (доля базового nom)
    AMP_PYR_MAX   = 3    макс. добавок на одну базовую позицию
    AMP_TRAIL_ACT = 0.0  трейлинг: активация после хода в пользу на эту долю от en
    AMP_TRAIL_DIST= 0.0  трейлинг: дистанция стопа от экстремума (peak/trough)
    AMP_TRAIL_LOCK= 0.0  мин. фикс.лок прибыли (стоп никогда не уходит в убыток после активации)

Каждая трейдинг-позиция (база+добавки) независима: свой nom, свой стоп, свой i1
(обе закрываются конец сессии или стоп). Пиramidная добавка входит ТОЛЬКО в сторону
прибыли (каскад профита), со своим стопом = базовому — это profit-distance вариант,
валидированный для направленных forex-стратегий.

Аргументы: argv[1]=risks(через ','), argv[2]=X, argv[3]=rat, argv[4]=L, argv[5]=entry, argv[6]=atr_n, argv[7]=year
"""
import os, pickle, sys, numpy as np, pandas as pd

BASE='/home/user/projects/tqa-f/'
sys.path.insert(0, BASE)
from strategies.trend_sma.data_provider import load_ticker_bars
from strategies.fibretr.detect import detect

def _eb(n,d):  # env bool
    v=os.environ.get(n)
    if v is None: return d
    return str(v)=='1'

CACHE=BASE+'research/h6-fibretr/ampl_boost/_m1cache'
LEV=40.0; START=100000.0
X=int(os.environ.get('FB_X',70)); ENTRY=os.environ.get('FB_ENTRY','both'); L=int(os.environ.get('FB_L',5)); RAT=float(os.environ.get('FB_RAT',4.0)); ATR_N=14
import sys as _s
_self_run = os.path.basename(_s.argv[0] or '').startswith('fibretr_mtm_amp')
if _self_run and len(_s.argv)>2:  # argv: risk X rat L entry atr_n year
    X=int(_s.argv[2]); RAT=float(_s.argv[3]); L=int(_s.argv[4]); ENTRY=_s.argv[5]
    ATR_N=int(_s.argv[6]) if len(_s.argv)>6 else 14
DEFAULT_T='eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audcad,audnzd,audjpy,gbpnzd,audchf,euraud,chfjpy,eurgbp,eurchf,eurjpy,eurnzd,eurcad,eurnok,gbpaud,gbpcad,gbpchf,gbpjpy,usdnok,usdzar,usdrub,eurrub,usdmxn,usddkk,eurdkk,usdsek,eursek,cnyrub,tryrub,usdcny,eurcny,usdtry,eurtry,usdsgd,usdils'
TICKERS=(os.environ.get('PRES_PAIRS') or DEFAULT_T).split(',')
YEAR=2026
if len(_s.argv)>7: YEAR=int(_s.argv[7])
# усилители
CMP   = _eb('AMP_COMPOUND', False)
PSTEP = float(os.environ.get('AMP_PYR_STEP','0') or 0)
PFRAC = float(os.environ.get('AMP_PYR_FRAC','1') or 1)
PMAX  = int(os.environ.get('AMP_PYR_MAX','3') or 0)
TACT  = float(os.environ.get('AMP_TRAIL_ACT','0') or 0)
TDIST = float(os.environ.get('AMP_TRAIL_DIST','0') or 0)
TLOCK = float(os.environ.get('AMP_TRAIL_LOCK','0') or 0)
AMP_ON = CMP or PSTEP>0 or TACT>0

TF=os.environ.get('FB_TF','15min')   # ТФ детектора (по умолчанию M15 — как в live; '60min'/'240min' = эксперимент)

def resample(bars):
    df=pd.DataFrame([{'ts':b['ts'],'o':b['opn'],'h':b['hi'],'l':b['lo'],'c':b['prc']} for b in bars]).set_index('ts')
    out=pd.DataFrame({'o':df['o'].resample(TF).first().dropna(),
                      'h':df['h'].resample(TF).max().dropna(),
                      'l':df['l'].resample(TF).min().dropna(),
                      'c':df['c'].resample(TF).last().dropna()}).dropna()
    return [{'ts':ts,'opn':float(o),'hi':float(h),'lo':float(l),'prc':float(c)}
            for ts,o,h,l,c in zip(out.index,out['o'],out['h'],out['l'],out['c'])]

DIAG={'both':0,'bo_first':0,'lim_first':0,'only_lim':0,'only_bo':0,'bo_worse_pips':0.0,'bo_n':0}


def make_events(pair, bars15):
    """ts_entry M1, ts_exit конец сессии, entry_px, стоп_px, side."""
    out=[]
    events=detect(bars15,{'X':X,'entry':ENTRY,'L':L,'rat':RAT,'atr_n':ATR_N})
    cl=np.array([b['prc'] for b in bars15]); op=np.array([b['opn'] for b in bars15])
    hi=np.array([b['hi'] for b in bars15]); lo=np.array([b['lo'] for b in bars15])
    tss=np.array([int(b['ts'].timestamp()) for b in bars15],dtype='int64')
    import datetime
    for e in events:
        t=int(e['idx_impulse'])
        if t<0 or t>=len(cl)-1: continue
        ddir=1 if e['direction']=='LONG' else -1
        hh,ll=float(e['hh']),float(e['ll'])
        if not(np.isfinite(hh) and np.isfinite(ll)) or hh<=ll: continue
        end_dt=e['sess_end_ts'].replace(tzinfo=datetime.timezone.utc)
        end_ep=int(end_dt.timestamp())
        if end_ep<=tss[t]: continue
        rng=hh-ll; f=X/100.0
        lvl=hh-f*rng if ddir==1 else ll+f*rng
        # филл ищем ТОЛЬКО до конца сессии: иначе entry уезжает за ts_exit
        # (движок такие сделки молча отбрасывает i1<=i), а набор сделок зависит
        # от того, сколько будущих баров уже загружено -> live!=bt.
        end_pos=int(np.searchsorted(tss,end_ep,side='left'))-1
        if end_pos<=t: continue
        rmin=np.minimum.accumulate(lo[t+1:end_pos+1]); rmax=np.maximum.accumulate(hi[t+1:end_pos+1])
        wlen=len(rmin)
        if ddir==1:   # LONG: ретест снизу (running min), пробой вверх
            lim_pos=int(np.searchsorted(-rmin,-lvl,side='left')); lim_ok=lim_pos<wlen and rmin[lim_pos]<=lvl
            bo_pos=int(np.searchsorted(rmax,hh,side='right')); bo_ok=bo_pos<wlen and rmax[bo_pos]>hh
        else:         # SHORT: ретест сверху (running max), пробой вниз
            lim_pos=int(np.searchsorted(rmax,lvl,side='left')); lim_ok=lim_pos<wlen and rmax[lim_pos]>=lvl
            bo_pos=int(np.searchsorted(-rmin,-ll,side='right')); bo_ok=bo_pos<wlen and rmin[bo_pos]<ll
        pos=-1; filled=False; epx=None
        if ENTRY=='both' and lim_ok and bo_ok:
            # КАУЗАЛЬНО: что случилось РАНЬШЕ — лимитка или пробой (ничья -> лимитка).
            # «лимитка в приоритете, если коснётся когда-нибудь в сессии» = заглядывание
            # вперёд: live решает на баре, и пробой, взятый до касания лимитки, в
            # бэктесте не должен исчезать (иначе live!=bt на каждом breakout-входе).
            DIAG['both']+=1
            if lim_pos <= bo_pos:
                DIAG['lim_first']+=1; filled=True; pos=lim_pos; epx=lvl
            else:
                # вход пробоем ДО касания лимитки: цена хуже (или равна) лимитной
                bp=hh if ddir==1 else ll
                DIAG['bo_first']+=1; DIAG['bo_n']+=1
                DIAG['bo_worse_pips']+=(bp-lvl)*ddir
                filled=True; pos=bo_pos; epx=bp
        elif ENTRY=='limit' and lim_ok: filled=True; pos=lim_pos; epx=lvl
        elif ENTRY=='breakout' and bo_ok: filled=True; pos=bo_pos; epx=hh if ddir==1 else ll
        elif ENTRY=='both':
            if lim_ok: DIAG['only_lim']+=1; filled=True; pos=lim_pos; epx=lvl
            elif bo_ok: DIAG['only_bo']+=1; filled=True; pos=bo_pos; epx=hh if ddir==1 else ll
        if not filled: continue
        ts_entry=tss[t+1+pos]
        ts_exit=end_ep
        stop=ll if ddir==1 else hh
        out.append((pair,ts_entry,ts_exit,epx,stop,hh,ll,'l' if ddir==1 else 's'))
    return out

def load_m1(p, start_ts, end_ts):
    s=pd.to_datetime(start_ts,unit='s').strftime('%Y-%m-%d')
    e=pd.to_datetime(end_ts,unit='s').strftime('%Y-%m-%d')
    bars=load_ticker_bars(p, s, e)
    return pd.DataFrame({'ts':[b['ts'] for b in bars],'px':[b['prc'] for b in bars]})

def run_year(y, RISKS):
    trades=[]
    for p in TICKERS:
        try:
            bars=load_ticker_bars(p, f'{y}-01-01', f'{y}-12-31')
        except Exception:
            continue
        b15=resample(bars)
        trades.extend(make_events(p,b15))
    if not trades:
        print('no trades'); return
    print('DIAG', {k:(round(v,6) if isinstance(v,float) else v) for k,v in DIAG.items()}, flush=True)
    df=pd.DataFrame(trades,columns=['pair','ts_entry','ts_exit','entry','stop','hh','ll','side'])
    df=df.sort_values('ts_entry').reset_index(drop=True)
    pairs=sorted(df['pair'].unique())
    m1={}
    for p in pairs:
        m1[p]=load_m1(p,df['ts_entry'].min(),df['ts_exit'].max())
    g1=np.concatenate([m1[p]['ts'].values.astype('datetime64[s]').astype('int64') for p in pairs])
    tmin=df['ts_entry'].min(); tmax=df['ts_exit'].max()
    grid=np.unique(g1)
    grid=grid[(grid>=tmin)&(grid<=tmax)]
    gi={p:m1[p]['ts'].values.astype('datetime64[s]').astype('int64') for p in pairs}
    px={p:m1[p]['px'].values for p in pairs}
    pxg={}
    for p in pairs:
        idx=np.searchsorted(gi[p],grid,side='right')-1
        pxg[p]=px[p][np.clip(idx,0,len(px[p])-1)]
    tr=[]
    for _,r in df.iterrows():
        i0=int(np.searchsorted(grid,r['ts_entry'])); i1=int(np.searchsorted(grid,r['ts_exit']))
        tr.append((r['pair'],i0,i1,r['entry'],r['stop'],r['side']))
    tr.sort(key=lambda x:x[1]); obi={}
    for t in tr: obi.setdefault(t[1],[]).append(t)
    for RISK in RISKS:
        eq=START; mu=0.0; op=[]; fil=0; skip=0; stops=0; exits=0; wins=0; lost=0
        pyr_adds=0
        eqarr=np.zeros(len(grid))
        def close_pnl(p,en,nom,st,side,pxo):
            return nom*(pxo-en)/en if side!='s' else nom*(en-pxo)/en
        # o = dict: i1,pair,en,nom,st,side, base(bool), pyr (число сделанных добавок), peak,tph
        def new_o(i1,p,en,nom,st,side,base=True):
            return {'i1':i1,'p':p,'en':en,'nom':nom,'st':st,'side':side,'base':base,
                    'pyr':0,'peak':pxg[p][i] if i<len(grid) else en,'act':False}
        for i in range(len(grid)):
            keep=[]
            for o in op:  # закрытие по i1 (конец сессии) — строго по pxo, как база
                if i>=o['i1']:
                    pxo=pxg[o['p']][i]
                    pnl=close_pnl(o['p'],o['en'],o['nom'],o['st'],o['side'],pxo)
                    eq+=pnl; wins+=pnl>0; lost+=pnl<0
                    mu-=o['nom']/LEV; exits+=1
                else:
                    keep.append(o)
            # трейлинг + peak обновление (дл открытых, i<i1)
            for o in keep:
                p=o['p']; en=o['en']; side=o['side']; pxo=pxg[p][i]
                if side=='s':  # short: в пользу = вниз
                    o['peak']=min(o['peak'],pxo)
                    if TACT>0:
                        moved=(o['peak']-en)/en if en>0 else 0  # отрицательно (вниз)
                        if moved<=-TACT and not o['act']:
                            o['act']=True
                        if o['act']:
                            base = pxg[p][i]*(1+TDIST) + en*TLOCK
                            o['st']=min(o['st'], base)  # стоп двигаем ВНИЗ (к прибыли)
                else:  # long
                    o['peak']=max(o['peak'],pxo)
                    if TACT>0:
                        moved=(o['peak']-en)/en
                        if moved>=TACT and not o['act']:
                            o['act']=True
                        if o['act']:
                            base = pxg[p][i]*(1-TDIST) - en*TLOCK
                            o['st']=max(o['st'], base)
            # стоп-проверка только для остающихся (i<i1), как база
            newkeep=[]
            for o in keep:
                hit = pxg[o['p']][i]>=o['st'] if o['side']=='s' else pxg[o['p']][i]<=o['st']
                if hit:
                    st=o['st']; en=o['en']; nom=o['nom']; side=o['side']
                    pnl=nom*(en-st)/en if side=='s' else nom*(st-en)/en
                    eq+=pnl; wins+=pnl>0; lost+=pnl<0
                    mu-=nom/LEV; stops+=1
                else:
                    newkeep.append(o)
            op=newkeep
            # открытие новых (базовые) + пирамидные добавки по уровню хода
            for t in obi.get(i,[]):
                p,i0,i1,en,st,side=t
                if i1<=i or en<=0: continue
                sd=abs(st-en)/en
                if sd<=0: continue
                nom=(eq if CMP else START)*RISK/sd
                if mu+nom/LEV>eq: skip+=1; continue
                mu+=nom/LEV; op.append(new_o(i1,p,en,nom,st,side)); fil+=1
            if PSTEP>0:
                # пирамидинг в риск-пространстве: шаг = PSTEP × стоп-дистанции базовой (в R).
                # Пиramidит ТОЛЬКО база (base=True); добавки (base=False) дальше не пирамидятся.
                addl=[]
                for o in op:
                    if not o['base'] or o['pyr']>=PMAX: continue
                    en=o['en']; side=o['side']; p=o['p']
                    pxo=pxg[p][i]
                    sd=abs(o['st']-en)/en
                    if sd<=0: continue
                    nxt=o['pyr']+1
                    lvl=en*(1+nxt*PSTEP*sd) if side!='s' else en*(1-nxt*PSTEP*sd)
                    if pxo>=lvl if side!='s' else pxo<=lvl:
                        if o['pyr']<PMAX:
                            nom=o['nom']*PFRAC
                            if mu+nom/LEV<=eq:
                                o['pyr']+=1
                                addl.append(new_o(o['i1'],p,lvl,nom,o['st'],side,base=False))
                for ao in addl:
                    op.append(ao); pyr_adds+=1; mu+=ao['nom']/LEV
            pnl=0.0
            for o in op:
                p,en,nom,st,side=o['p'],o['en'],o['nom'],o['st'],o['side']
                pxo=pxg[p][i]
                pnl+= nom*(pxo-en)/en if side!='s' else nom*(en-pxo)/en
            eqarr[i]=eq+pnl
        peak=np.maximum.accumulate(eqarr)
        dd=((eqarr-peak)/peak).min()
        ret=(eqarr[-1]/eqarr[0]-1)*100
        amptag='CMP' if CMP else ''
        if PSTEP>0: amptag+=f' PYR{PSTEP:g}×{PFRAC:g}x{PMAX}'
        if TACT>0: amptag+=f' TRAIL{TACT:g}/{TDIST:g}/l{TLOCK:g}'
        print(f'X={X} rat={RAT} L={L} ent={ENTRY} {y} RISK={RISK}{amptag}: events={len(df)} filled={fil} gate_skip={skip} stops={stops} exits={exits} pyr_adds={pyr_adds} WR={wins/(wins+lost)*100:.1f}% ret={ret:+.1f}% MaxDD={dd*100:.2f}%')

if __name__=='__main__':
    RISKS=([float(a) for a in sys.argv[1].split(',')] if len(sys.argv)>1 and ',' in sys.argv[1]
           else ([float(sys.argv[1])] if len(sys.argv)>1 else [0.01]))
    run_year(YEAR, RISKS)

def pending_events(pair, bars15):
    """События на ПОСЛЕДНЕМ баре, где лимитка ещё не исполнена (касания не было).
    Для live: ставим pending-ордер на уровне отката вместо рыночного входа.
    Возвращает [(pair, te, lvl, stop, sess_end_ts, short)]."""
    if not bars15 or len(bars15) < 30:
        return []
    events = detect(bars15, {'X': X, 'entry': ENTRY, 'L': L, 'rat': RAT, 'atr_n': ATR_N,
                                'allow_open_end': True})
    t_last = len(bars15) - 1
    cl = float(bars15[-1]['prc'])
    out = []
    import datetime
    for e in events:
        t = int(e['idx_impulse'])
        if t != t_last:
            continue
        ddir = 1 if e['direction'] == 'LONG' else -1
        hh, ll = float(e['hh']), float(e['ll'])
        if not (np.isfinite(hh) and np.isfinite(ll)) or hh <= ll:
            continue
        rng = hh - ll
        f = X / 100.0
        lvl = hh - f * rng if ddir == 1 else ll + f * rng
        # цена уже за уровнем -> касание состоялось (лимитка не нужна)
        if ddir == 1 and cl <= lvl:
            continue
        if ddir == -1 and cl >= lvl:
            continue
        end_dt = e['sess_end_ts'].replace(tzinfo=datetime.timezone.utc)
        end_ts = int(end_dt.timestamp())
        te = int(pd.Timestamp(bars15[t]['ts']).value // 10**9)
        if end_ts <= te:
            continue
        out.append((pair, te, float(lvl), float(ll if ddir == 1 else hh), end_ts, ddir == -1))
    return out
