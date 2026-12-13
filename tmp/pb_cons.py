#!/usr/bin/env python3
"""Портфельный бэктест: фибо + грид на ОБЩЕЙ кривой капитала и ОБЩЕМ ГО.

Модель (из одновременности 13-16%: статический делёж НЕ корректен, нужен общий ГО-агрегатор):
- ОБЩАЯ equity eq: НОМИНАЛ каждой сделки считается от текущей ОБЩЕЙ eq: nom = eq*RISK_s / sd_s
  (компаунд), где sd_s = стоп-дистанция своей стратегии, RISK_s — свой риск стратегии.
- ОБЩИЙ ГО-гейт на совокупность всех открытых позиций обеих стратегий:
      mu = sum(nom/LEV) по ВСЕМ открытым;  вход только если mu + nom/LEV <= eq  (полное ГО, knur=1).
- Приоритетный пул: на одном баре сначала входы ФИБО, затем ГРИД (грид берёт остаток маржи).
  Флаг PRIO=fibo|fcfs (env).
- Сигналы БЕРУТСЯ ИЗ ПРОВЕРЕННЫХ МОДУЛЕЙ:
    фибо -> fibretr_mtm_amp.make_events+resample   (стоп = ll/hh, держит до конца сессии i1)
    грид -> grid_mtm_amp.grid_trades (Cache, CONF)  (закрытие фиксировано TP/стоп на ej, exit_pr=ex)
  Никакой логики детекторов не дублируется — только унификация сторон и единый MTM.

Семантика сторон в портфеле (единая): 's' = короткая позиция (PnL при падении), 'l' = длинная (PnL при росте).
  фибо: side из детектора уже в этой семантике ('l'/'s').
  грид: side==+1 (импульс LONG, ловит откат вниз) => фактически SHORT; side==-1 => фактически LONG.
        PnL грид считаем по exit_pr (TP/стоп схлопнут детектором в ej, держим ровно до i1).

Аргументы: argv[1]=RISK_fibo (def 0.003), argv[2]=RISK_grid (def 0.0015). env PRES_YEAR, PRES_PAIRS, PRIO.
Пирамидинг/трейлинг в портфеле ВЫКЛ (компаунд только) — фокус на портфельной модели ГО.
"""
import os, sys, importlib, datetime
import numpy as np, pandas as pd
sys.path.insert(0,'/home/user/projects/tqa-f')
sys.path.insert(0,'/home/user/projects/tqa-f/research/h6-fibretr')

import fibretr_mtm_amp as FB
import grid_mtm_amp as GR
import sweep_fon_fibretr_v2 as SW

LEV=FB.LEV; START=FB.START
LEV=float(os.environ.get('PLEV',LEV))   # LEV брокера: live=25, research=40 (PLEV=25 = паритет с live)
YEAR=int(os.environ.get('PRES_YEAR','2026'))
TICKERS=(os.environ.get('PRES_PAIRS',
    'eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audjpy,chfjpy,eurgbp,eurjpy,gbpchf,gbpjpy').split(','))
PRIO=os.environ.get('PRIO','fibo')
NOCOMP=os.environ.get('NOCOMP','0')=='1'   # выключить компаунд: номинал от фикс. START (валидация без реинвеста)
REINV=float(os.environ.get('REINV','1.0'))   # доля ЗАРАБОТАННОГО, что реинвестируется (0=без компаунда, 1=полный)
CAP=float(os.environ.get('CAP','0'))   # кап роста базы в кр. START (0=без капа); база=min(база, START*CAP)
EWMA=float(os.environ.get('EWMA','0'))  # вариант 3: период сглаживания eq (0=выкл); база=START+REINV*ema(eq-START)
SLIP=float(os.environ.get('SLIP','0'))    # slippage доля от цены, на вход И выход (реалистич. 0.0001~1bp)
SPREAD=float(os.environ.get('SPREAD','0'))   # множитель спреда из SPECS на входе (0=без спреда, 1=канон, 2=стресс)
def _spr(pair):
    from tqa_f.data.forex_specs import SPECS
    return SPECS[pair][3]*SPECS[pair][1]
SWAP=int(os.environ.get('SWAP','0'))   # 1=начислять свопы за ночи (ролловер 21:00 UTC, среда x3)
def _swap_rel(pair, short, en, t0, t1):
    """Своп в долях цены входа: pts*point/en за ночь, среда x3. t0..t1 — epoch сек."""
    if not SWAP or t1 <= t0: return 0.0
    from tqa_f.data.forex_specs import SPECS
    sp_ = SPECS[pair]; sw = sp_[6] if short else sp_[5]
    if sw == 0: return 0.0
    d = datetime.datetime.utcfromtimestamp(t0)
    nxt = datetime.datetime(d.year, d.month, d.day, 21, 0, 0)
    if nxt.timestamp() <= t0: nxt += datetime.timedelta(days=1)
    n = 0.0
    while nxt.timestamp() <= t1:
        n += 3.0 if nxt.weekday() == 2 else 1.0
        nxt += datetime.timedelta(days=1)
    return sw * sp_[1] / en * n
DSP=float(os.environ.get('DAILY_STOP','0') or 0)  # дневной стоп-кран: доля от eq на открытие дня (0=выкл)
UTIL=float(os.environ.get('UTIL','1.0'))  # кэп утилизации ГО: mu <= UTIL*emod (1.0=как есть)
MAXLEV=float(os.environ.get('MAXLEV','0'))  # кэп фактического плеча: сумма номиналов <= MAXLEV*eq (0=выкл)
# --- пирамидинг (фибретра): доливки в сторону сделки по уровням en*(1±k*PYR_STEP*sd) ---
PYR_ADD=float(os.environ.get('PYR_ADD','0'))   # доля базового номинала на ступень (0=выкл)
PYR_MAX=int(os.environ.get('PYR_MAX','0'))     # число ступеней
PYR_STEP=float(os.environ.get('PYR_STEP','0.5'))  # шаг в единицах стоп-дистанции sd
PYR_SL=os.environ.get('PYR_SL','parent')  # 'parent'=стоп родителя (было), 'be'=стоп в точке входа родителя
# --- тормоз компаунда: масштаб риска падает линейно с DD от пика ---
DDPROT=float(os.environ.get('DDPROT','0'))     # DD (доля от пика), с которого риск режется
DDMAX=float(os.environ.get('DDMAX','0'))       # DD, где множитель = DDFLOOR (0 => 2*DDPROT)
DDFLOOR=float(os.environ.get('DDFLOOR','0'))   # нижняя граница множителя риска (0=полный стоп входов)
# --- трейлинг стопа (фибо: держит до закрытия сессии, стоп едет за экстремумом) ---
TRAILK=float(os.environ.get('TRAILK','0'))     # дистанция стопа от экстремума в единицах sd (0=выкл)
TRAILACT=float(os.environ.get('TRAILACT','1.0'))  # активация: ход в sd до первого подтягивания
STOPMODE=os.environ.get('STOPMODE','touch')  # 'touch'=как live: стоп-ордер ловит прокол, исполнение по уровню стопа; ''=только по закрытию бара; 'x'=стресс по экстремуму
MINSD=float(os.environ.get('MINSD','0'))  # отсев мелочи: пропускать сделки, где стоп-дистанция < MINSD спредов пары
XHOLD=int(os.environ.get('XHOLD','0'))    # эксперимент: выход через N минут вместо session end (0=как есть)
if os.environ.get('STOPX')=='1': STOPMODE='x'   # backward-compat (STOPX=0 не должен включать стресс)

# ---------- грид сделки: (pair, i0ts, i1ts, entry, stop, exit_pr, short_bool) ----------
FROM_=os.environ.get('PRES_FROM') or f'{YEAR}-01-01'   # срез внутри года (режим рынка); конец — как было
os.environ['PRES_YEAR']=str(YEAR)
def grid_trades_unified():
    importlib.reload(SW)
    from sweep_fon_fibretr_v2 import Cache
    out=[]
    for p in TICKERS:
        C=Cache(p)
        for (pair,j0,ej,entry,stop,ex,side) in GR.grid_trades(C,*GR.CONF):
            short = (side==1)   # LONG-импульс -> ловит откат вниз -> short
            out.append((pair,int(C.ts_int[j0]),int(C.ts_int[ej]),float(entry),float(stop),float(ex),short))
    return out

# ---------- фибо сделки: (pair, i0ts, i1ts, entry, stop, None, short_bool) ----------
def fibo_trades_unified():
    out=[]
    for p in TICKERS:
        try: bars=FB.load_ticker_bars(p, FROM_, f'{YEAR}-12-31')
        except Exception: continue
        b15=FB.resample(bars)
        for (pair,et,xt,en,st,hh,ll,side) in FB.make_events(p,b15):
            out.append((pair,int(et),int(xt),float(en),float(st),None, side=='s'))
    return out

# ---------- общий MTM ----------
def prepare():
    P={}
    fg=fibo_trades_unified(); gs=grid_trades_unified()
    rows=[]
    for strat,t in (('fibo',x) for x in fg): rows.append((strat,)+t)
    for strat,t in (('grid',x) for x in gs): rows.append((strat,)+t)
    if not rows: print('no trades'); return
    df=pd.DataFrame(rows,columns=['strat','pair','ts_entry','ts_exit','entry','stop','exit_pr','short']).sort_values('ts_entry')
    prs=sorted(set(df['pair']))
    m1={}
    for p in prs:
        s=pd.to_datetime(df['ts_entry'].min(),unit='s').strftime('%Y-%m-%d')
        e=pd.to_datetime(df['ts_exit'].max(),unit='s').strftime('%Y-%m-%d')
        try: bars=FB.load_ticker_bars(p,s,e)
        except Exception: continue
        m1[p]=pd.DataFrame({'ts':[int(b['ts'].replace(tzinfo=datetime.timezone.utc).timestamp()) for b in bars],'px':[b['prc'] for b in bars],
                            'hi':[b['hi'] for b in bars],'lo':[b['lo'] for b in bars]})
    grid=np.unique(np.concatenate([m1[p]['ts'].values.astype('int64') for p in prs]))
    grid=grid[(grid>=int(df['ts_entry'].min()))&(grid<=int(df['ts_exit'].max()))]
    gi={p:m1[p]['ts'].values.astype('int64') for p in prs}; px={p:m1[p]['px'].values for p in prs}
    pxg={p:px[p][np.clip(np.searchsorted(gi[p],grid,side='right')-1,0,len(px[p])-1)] for p in prs}
    def _al(f):
        return {p:m1[p][f].values[np.clip(np.searchsorted(gi[p],grid,side='right')-1,0,len(m1[p])-1)] for p in prs}
    pxh=_al('hi'); pxl=_al('lo')
    tr=[]
    for _,r in df.iterrows():
        i0=int(np.searchsorted(grid,r['ts_entry'])); i1=int(np.searchsorted(grid,r['ts_exit']))
        if XHOLD>0: i1=min(i0+XHOLD,len(grid)-1)   # эксперимент: выход не по часам, а через N минут
        tr.append((r['strat'],r['pair'],i0,i1,r['entry'],r['stop'],r['exit_pr'],r['short'],1.0))
    if PYR_MAX>0 and PYR_ADD>0:
        # доливка — отдельная позиция с тем же выходом i1 и стопом; уровень берётся
        # по ходу цены от входа в долях sd (каузально: касание в баре j)
        adds=[]
        for (st_,pr,i0,i1,en,stp,ex,sh,ps) in tr:
            if st_!='fibo' or sh is None: continue
            sd=abs(stp-en)/en
            if sd<=0: continue
            for k in range(1,PYR_MAX+1):
                lvl = en*(1-k*PYR_STEP*sd) if sh else en*(1+k*PYR_STEP*sd)
                seg = pxl[pr][i0+1:i1] if sh else pxh[pr][i0+1:i1]
                h = np.nonzero(seg<=lvl)[0] if sh else np.nonzero(seg>=lvl)[0]
                if h.size==0: continue
                j=i0+1+int(h[0])
                if j>=i1: continue
                if PYR_SL=='be':
                    # доливка без риска: стоп в точке входа родителя -> худший исход 0;
                    # риск масштабируем на (k*STEP), чтобы номинал остался ~PYR_ADD от базового
                    adds.append(('fibo',pr,j,i1,float(lvl),en,0.0,sh,-PYR_ADD*k*PYR_STEP))
                else:
                    adds.append(('fibo',pr,j,i1,float(lvl),stp,0.0,sh,-PYR_ADD))   # ps<0 = доливка
        tr+=adds
    # приоритет на одном баре: фибо раньше грид (или наоборот по PRIO)
    first = 'fibo' if PRIO=='fibo' else 'grid'
    tr.sort(key=lambda x:(x[2], 0 if x[0]==first else 1))
    obi={}
    for t in tr: obi.setdefault(t[2],[]).append(t)
    return dict(grid=grid,pxg=pxg,pxh=pxh,pxl=pxl,obi=obi,tr=tr)

def sim(P,RF,RG,symcap=0.0):
    grid=P['grid']; pxg=P['pxg']; obi=P['obi']; pxh=P.get('pxh'); pxl=P.get('pxl')
    eq=START; mu=0.0; op=[]; fil=0; skip=0; stophits=0; exi=0; wins=0; lost=0; fpyr=0
    pexp={}; scal=0
    spnl={'fibo':0.0,'grid':0.0}   # накопленный закрытый PnL по стратегиям
    _xd=[]
    eqarr=np.zeros(len(grid)); dda=np.full(len(grid),np.nan)
    def close_pnl(short,en,pxo):
        return ((pxo-en)/en) if not short else ((en-pxo)/en)
    def slip_px(short,pxo):
        # выход хуже: short продаёт (получает ниже), long покупает обратно (выше) -> доход меньше
        return pxo*(1-SLIP) if short else pxo*(1+SLIP)
    def slip_en(short,e,pair=None):
        # вход хуже: short входит продажей (ниже цена = меньше доход), long покупкой (выше = меньше)
        e = e*(1-SLIP) if short else e*(1+SLIP)
        if SPREAD>0 and pair:          # спред из SPECS, один раз на круг (вход хуже на полный спред)
            _s = _spr(pair)*SPREAD
            e = e - _s if short else e + _s
        return e
    # o=(strat,pair,i1,en,st,ex,short,nom)
    max_util=0.0
    ema_eq=START   # вариант 3: сглаженное eq
    k=2.0/(EWMA+1.0) if EWMA>0 else 0.0
    cur_day=None; day_open=START; halted=False; halts=0
    fopen={}      # счётчик открытых fibo по (pair,i1) — для проверки родителя при доливке
    peak_eq=START; brake_min=1.0; brakes=0
    _td=[] if os.environ.get('TDUMP') else None
    for i in range(len(grid)):
        max_util=max(max_util, mu/eq if eq>0 else 0)
        emod = START + REINV*(eq-START)   # рабочий капитал при частичном реинвесте
        if EWMA>0: emod = START + REINV*(ema_eq-START)   # вариант 3: от сглаженного eq
        if CAP>0 and emod>START*CAP: emod=START*CAP   # кап роста базы (вариант 2)
        keep=[]
        for o in op:
            strat,pair,i1,en,st,ex,short,nom,ps=o[:9]
            if i>=i1:
                pxo=ex if ex>0 else pxg[pair][i]   # ex>0: фиксированный выход (грид); иначе рыночный (фибо)
                pnl=nom*close_pnl(short,en,slip_px(short,pxo))
                if SWAP: pnl += nom*_swap_rel(pair,short,en,o[11],int(grid[i]))
                eq+=pnl; spnl[strat]+=pnl
                if os.environ.get('DBG3') and not np.isfinite(pnl):
                    print('DBG3 close-nan',strat,pair,i1,'i',i,'en',en,'st',st,'ex',ex,'short',short,'nom',nom,'pxo',pxo,'eq',eq)
                    sys.exit(0)
                wins+=pnl>0; lost+=pnl<0; mu-=nom/LEV; pexp[pair]-=nom; exi+=1
                if _td is not None: _td.append((strat,pair,int(grid[i]),float(en),float(st),float(pxo),int(short),float(nom),float(pnl),'exit',ps))
                if strat=='fibo': fopen[(pair,i1)]=fopen.get((pair,i1),0)-1
            else:
                keep.append(o)
        # стоп-проверка для ещё открытых (только у тех, кто держит до конца сессии без фикс. ex)
        newkeep=[]
        for o in keep:
            strat,pair,i1,en,st,ex,short,nom,ps=o[:9]
            if ex>0:
                newkeep.append(o); continue   # грид: схлопнут детектором, стоп на i1 уже учтён
            pxo=pxg[pair][i]
            hit = (pxo<=st) if not short else (pxo>=st)
            if STOPMODE and pxh is not None:
                # 'touch': триггер по экстремуму (стоп-ордер видит прокол), исполнение по уровню стопа
                # 'x': стресс — исполнение по худшему экстремуму бара
                xw = pxl[pair][i] if not short else pxh[pair][i]
                hit = (xw<=st) if not short else (xw>=st)
                if hit and STOPMODE=='x': pxo=xw
            if hit:
                if os.environ.get('XDUMP'):
                    _xd.append((strat,pair,int(grid[i]),float(st),float(pxo),float(pxg[pair][i]),int(short),float(nom),STOPMODE or 'close'))
                fillpx = pxo if STOPMODE=='x' else st
                pnl=nom*close_pnl(short,en,slip_px(short,fillpx))
                if SWAP: pnl += nom*_swap_rel(pair,short,en,o[11],int(grid[i]))
                eq+=pnl; spnl[strat]+=pnl
                wins+=pnl>0; lost+=pnl<0; mu-=nom/LEV; pexp[pair]-=nom; stophits+=1
                if _td is not None: _td.append((strat,pair,int(grid[i]),float(en),float(st),float(fillpx),int(short),float(nom),float(pnl),'stop',ps))
                if strat=='fibo': fopen[(pair,i1)]=fopen.get((pair,i1),0)-1
            else:
                # трейлинг: стоп едет за благоприятным экстремумом ТОЛЬКО вперёд (ratchet),
                # экстремум берём с ЭТОГО бара, стоп переносим на следующий (без look-ahead)
                if TRAILK>0 and pxh is not None:
                    sd=o[9]
                    if not short:
                        b=max(o[10],pxh[pair][i]); o[10]=b
                        if b-en>=TRAILACT*sd: ns=max(st, b-TRAILK*sd)
                        else: ns=st
                        if ns>st: o[4]=ns
                    else:
                        b=min(o[10] if o[10]>0 else 1e18, pxl[pair][i]); o[10]=b
                        if en-b>=TRAILACT*sd: ns=min(st, b+TRAILK*sd)
                        else: ns=st
                        if ns<st: o[4]=ns
                if os.environ.get('TRDBG') and pair==os.environ['TRDBG'] and abs(en-float(os.environ['TREN']))<1e-6:
                    print('TRD ts=%d i=%d st=%.6f best=%.6f hi=%.6f lo=%.6f' % (grid[i], i, st, o[10], pxh[pair][i], pxl[pair][i]))
                newkeep.append(o)
        op=newkeep
        # --- дневной стоп-кран: база = eq на открытие дня (prev bar), проверка по MTM ---
        d=int(grid[i]//86400)
        if d!=cur_day:
            cur_day=d; halted=False; day_open=eqarr[i-1] if i>0 else START
        if DSP>0 and not halted and op:
            mtm=eq+sum(nom*close_pnl(sh,en,pxg[pr][i]) for _,_p,_i1,en,_st,_ex,sh,nom,_ps,*_r in op for pr in [_p])
            if mtm<=day_open*(1-DSP):
                for _,_p,_i1,en,_st,_ex,sh,nom,_ps,*_r in op:
                    pnl=nom*close_pnl(sh,en,slip_px(sh,pxg[_p][i])); eq+=pnl; spnl[_]+=pnl
                    wins+=pnl>0; lost+=pnl<0; exi+=1
                op=[]; mu=0.0; pexp={}; fopen={}; halted=True; halts+=1
        # тормоз компаунда: DD от пика eq -> множитель риска (1 -> DDFLOOR), при 0 входы стоп
        if DDPROT>0:
            # DD считаем по MTM (eq + открытые по рынку), иначе тормоз не видит просадки внутри позиций
            _m=eq+sum(_nm*close_pnl(_sh,_en,pxg[_p][i]) for _s,_p,_i1,_en,_st,_ex,_sh,_nm,_ps,*_r in op)
            peak_eq=max(peak_eq,_m)
            ddn=1.0-_m/peak_eq if peak_eq>0 else 0.0
            if ddn<=DDPROT: mult=1.0
            else:
                _dm = DDMAX if DDMAX>DDPROT else 2*DDPROT
                mult=max(DDFLOOR, 1.0-(ddn-DDPROT)/(_dm-DDPROT))
            if mult<1.0:
                brakes+=1; brake_min=min(brake_min,mult)
        else:
            mult=1.0
        for t in (obi.get(i,[]) if (not halted and mult>0) else []):
            strat,pair,i0,i1,en,st,ex,short,ps=t
            if i1<=i or en<=0: continue
            sd=abs(st-en)/en
            if sd<=0: continue
            if MINSD>0 and sd*en < MINSD*_spr(pair)*max(SPREAD,1.0): skip+=1; continue   # мелочь: стоп уже MINSD спредов (спред масштабируется стрессом)
            if ps<0 and fopen.get((pair,i1),0)<=0: skip+=1; continue   # доливка без живого родителя
            risk=(RF if strat=='fibo' else RG)*abs(ps)*mult
            base_e = START + REINV*(eq-START) if not NOCOMP else START
            nom=emod*risk/sd
            if symcap>0:                      # бюджет на символ = риск ОДНОЙ сделки
                budget=emod*risk/sd; used=pexp.get(pair,0.0)
                if used>=budget*(1-1e-9): skip+=1; continue
                if used+nom>budget: nom=budget-used; scal+=1
            if MAXLEV>0:                      # кэп фактического плеча по equity (защита от стопаута на тике)
                room=MAXLEV*eq-mu*LEV
                if room<=0: skip+=1; continue
                if nom>room: nom=room; scal+=1
            if mu+nom/LEV>emod*UTIL: skip+=1; continue
            mu+=nom/LEV; pexp[pair]=pexp.get(pair,0.0)+nom; e_=slip_en(short,en,pair)
            if os.environ.get('CONS_ENTRY'):   # консервативно: вход по цене начала бара касания, а не по уровню
                e_=slip_en(short,pxg[pair][i],pair)
            if os.environ.get('CONS_STOP') and ((pxl[pair][i]<=st) if not short else (pxh[pair][i]>=st)):
                pnl=nom*close_pnl(short,e_,slip_px(short,st))   # стоп пробит в баре входа
                eq+=pnl; spnl[strat]+=pnl; wins+=pnl>0; lost+=pnl<0; mu-=nom/LEV; pexp[pair]-=nom; stophits+=1
                if _td is not None: _td.append((strat,pair,int(grid[i]),float(e_),float(st),float(st),int(short),float(nom),float(pnl),'stop0',ps))
                continue
            op.append([strat,pair,i1,e_,st,ex,short,nom,ps,abs(st-en),0.0,int(grid[i])])  # 9=sdpx,10=best,11=ts входа (своп)
            if _td is not None: _td.append((strat,pair,int(grid[i]),float(e_),float(st),0.0,int(short),float(nom),0.0,'open',ps))
            fil+=1
            if strat=='fibo':
                fopen[(pair,i1)]=fopen.get((pair,i1),0)+1
                if ps<0: fpyr+=1
        pnl=0.0
        for o in op:
            strat,pair,i1,en,st,ex,short,nom,ps=o[:9]
            pk=pxg[pair][i]
            if not np.isfinite(pk):
                import traceback; print('DBG3 pxg nan',strat,pair,'i',i,'/len',len(grid)); sys.exit(0)
            pnl+= nom*close_pnl(short,en,pk)
        if eq>0: max_util=max(max_util, mu/eq)
        eqarr[i]=eq+pnl
        if pxh is not None:
            _a=eq+pnl   # худший внутрибарный MTM (тик): adverse-экстремум, убыток по позиции капится её стопом
            for o in op:
                _s,_p,_i1,_en,_st,_ex,_sh,_nm,_ps=o[:9]
                _w=(max(pxl[_p][i],_st) if not _sh else min(pxh[_p][i],_st))
                _a+= _nm*close_pnl(_sh,_en,_w)
            dda[i]=_a
        if os.environ.get('DBGTOP') and i>0 and eqarr[i-1]>0:
            _d=eqarr[i]/eqarr[i-1]-1
            if _d<-0.03:
                per={}
                for o in op:
                    per[o[1]]=per.get(o[1],0.0)+o[7]*close_pnl(o[6],o[3],pxg[o[1]][i])
                print(f'DBGTOP i={i} {pd.to_datetime(grid[i],unit="s")} deq={_d*100:.2f}% eq={eqarr[i-1]:.0f}->{eqarr[i]:.0f} mu={mu:.0f} emod={emod:.0f} lev={mu*LEV/eqarr[i]:.2f}x nom={sum(o[7] for o in op):.0f} op={len(op)} per={ {k:round(v) for k,v in sorted(per.items(),key=lambda x:x[1])[:5]} }',flush=True)
        if EWMA>0: ema_eq = k*eq + (1-k)*ema_eq   # вариант 3: сглаживание фактическим eq
    peak=np.maximum.accumulate(eqarr); dd=((eqarr-peak)/peak).min()
    ddhl=float(np.nanmin(dda/peak-1)) if np.isfinite(dda).any() else float('nan')
    ret=(eqarr[-1]/eqarr[0]-1)*100
    # вклад стратегии = закрытый pnl + MTM её открытых на последнем баре
    rem={'fibo':0.0,'grid':0.0}
    for o in op:
        strat,pair,i1,en,st,ex,short,nom,ps=o[:9]
        rem[strat]+=nom*close_pnl(short,en,pxg[pair][len(grid)-1])
    tot=spnl['fibo']+spnl['grid']+rem['fibo']+rem['grid']
    wr=wins/(wins+lost)*100 if (wins+lost)>0 else 0
    if os.environ.get('DBG2'):
        import numpy as _np2
        print('DBG2 eqarr nan', _np2.isnan(eqarr).sum(), 'of', len(eqarr))
        # распределение направлений сделок
        print('DBG2 fill', fil, 'skip', skip, 'stops', stophits, 'exits', exi, 'wins', wins, 'lost', lost)
        print(f'PORTFOLIO fibo={RF} grid={RG} PRIO={PRIO} YEAR={YEAR}: filled={fil} gate_skip={skip} '
              f'stops={stophits} exits={exi} WR={wr:.1f}% ret={ret:+.1f}% MaxDD={dd*100:.2f}%') if False else None
    print(f'PORTFOLIO fibo={RF} grid={RG} PRIO={PRIO} YEAR={YEAR}: filled={fil} gate_skip={skip} '
          f'stops={stophits} exits={exi} WR={wr:.1f}% ret={ret:+.1f}% MaxDD={dd*100:.2f}% DDhl={ddhl*100:.2f}% max_util={max_util*100:.0f}%'+(f' maxlev={MAXLEV:.0f}' if MAXLEV>0 else '')+(f' symcap={symcap} scal={scal}' if symcap>0 else '')+(f' dstop={DSP:.3f} halts={halts}' if DSP>0 else '')+(f' pyr[n={fpyr} add={PYR_ADD} max={PYR_MAX} step={PYR_STEP}]' if PYR_MAX>0 else '')+(f' trail[k={TRAILK} act={TRAILACT}]' if TRAILK>0 else '')+(f' ddprot[{DDPROT:.2f}->{DDMAX or 2*DDPROT:.2f} bars={brakes} min={brake_min:.2f}]' if DDPROT>0 else ''))
    if _td is not None:
        pd.DataFrame(_td, columns=['strat','pair','ts','en','st','pxo','short','nom','pnl','why','ps']).to_csv(os.environ['TDUMP'], index=False)
        _df=pd.DataFrame(_td, columns=['strat','pair','ts','en','st','pxo','short','nom','pnl','why','ps'])
        _f=_df[_df.strat=='fibo']
        _st=_f[_f.why=='stop']
        print(f'TDUMP fibo n={len(_f)} stops={len(_st)} stop_pnl_mean=${_st.pnl.mean():.1f} '
              f'stop_win%={100*(_st.pnl>0).mean():.1f} win_mean=${_f[_f.pnl>0].pnl.mean():.1f} '
              f'loss_mean=${_f[_f.pnl<0].pnl.mean():.1f} pf={_f[_f.pnl>0].pnl.sum()/abs(_f[_f.pnl<0].pnl.sum()):.2f}')
    _p = os.environ.get('XDUMP')
    if _p:
        pd.DataFrame(_xd, columns=['strat','pair','ts','st','pxo','pxc','short','nom','stopx']).to_csv(_p, index=False)
        print(f'XDUMP -> {_p} rows={len(_xd)}')
    _p = os.environ.get('EQCSV')
    if _p:
        _n = min(len(grid), len(eqarr))
        pd.DataFrame({'ts': grid[:_n], 'eq': eqarr[:_n]}).to_csv(_p, index=False)
        print(f'EQCSV -> {_p} rows={_n}')
    if tot!=0:
        print(f'  вклад ftot=${tot:.0f}: fibo ${spnl["fibo"]+rem["fibo"]:.0f} ({100*(spnl["fibo"]+rem["fibo"])/tot:.1f}%) '
              f'| grid ${spnl["grid"]+rem["grid"]:.0f} ({100*(spnl["grid"]+rem["grid"])/tot:.1f}%) '
              f'[закрыто fibo ${spnl["fibo"]:.0f} grid ${spnl["grid"]:.0f} | MTM fibo ${rem["fibo"]:.0f} grid ${rem["grid"]:.0f}]')

def run(RF,RG):
    sim(prepare(),RF,RG)

if __name__=='__main__':
    # приоритет: argv[1]/argv[2] > env RISK_F/RISK_G > дефолт
    RF=float(sys.argv[1]) if len(sys.argv)>1 else float(os.environ.get('RISK_F','0.003'))
    RG=float(sys.argv[2]) if len(sys.argv)>2 else float(os.environ.get('RISK_G','0.0015'))
    if os.environ.get('DBG'):
        import numpy as _np
        fg=fibo_trades_unified(); gs=grid_trades_unified()
        print('DBG fibo',len(fg),'grid',len(gs))
        badf=[x for x in fg if not(_np.isfinite(x[3])) or x[3]<=0]
        badg=[x for x in gs if not(_np.isfinite(x[3])) or x[3]<=0 or not(_np.isfinite(x[5]))]
        print('DBG bad fibo entry',len(badf),'bad grid',len(badg))
        print('DBG sample fibo',fg[:2]); print('DBG sample grid',gs[:2])
        sys.exit(0)
    if os.environ.get('AB'):
        P=prepare()
        for sc in (0.0,1.0): sim(P,RF,RG,symcap=sc)
    else:
        run(RF,RG)