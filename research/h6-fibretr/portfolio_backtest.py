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
DSP=float(os.environ.get('DAILY_STOP','0') or 0)  # дневной стоп-кран: доля от eq на открытие дня (0=выкл)

# ---------- грид сделки: (pair, i0ts, i1ts, entry, stop, exit_pr, short_bool) ----------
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
        try: bars=FB.load_ticker_bars(p, f'{YEAR}-01-01', f'{YEAR}-12-31')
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
        m1[p]=pd.DataFrame({'ts':[b['ts'].timestamp() for b in bars],'px':[b['prc'] for b in bars]})
    grid=np.unique(np.concatenate([m1[p]['ts'].values.astype('int64') for p in prs]))
    grid=grid[(grid>=int(df['ts_entry'].min()))&(grid<=int(df['ts_exit'].max()))]
    gi={p:m1[p]['ts'].values.astype('int64') for p in prs}; px={p:m1[p]['px'].values for p in prs}
    pxg={p:px[p][np.clip(np.searchsorted(gi[p],grid,side='right')-1,0,len(px[p])-1)] for p in prs}
    tr=[]
    for _,r in df.iterrows():
        i0=int(np.searchsorted(grid,r['ts_entry'])); i1=int(np.searchsorted(grid,r['ts_exit']))
        tr.append((r['strat'],r['pair'],i0,i1,r['entry'],r['stop'],r['exit_pr'],r['short']))
    # приоритет на одном баре: фибо раньше грид (или наоборот по PRIO)
    first = 'fibo' if PRIO=='fibo' else 'grid'
    tr.sort(key=lambda x:(x[2], 0 if x[0]==first else 1))
    obi={}
    for t in tr: obi.setdefault(t[2],[]).append(t)
    return dict(grid=grid,pxg=pxg,obi=obi,tr=tr)

def sim(P,RF,RG,symcap=0.0):
    grid=P['grid']; pxg=P['pxg']; obi=P['obi']
    eq=START; mu=0.0; op=[]; fil=0; skip=0; stophits=0; exi=0; wins=0; lost=0
    pexp={}; scal=0
    spnl={'fibo':0.0,'grid':0.0}   # накопленный закрытый PnL по стратегиям
    eqarr=np.zeros(len(grid))
    def close_pnl(short,en,pxo):
        return ((pxo-en)/en) if not short else ((en-pxo)/en)
    def slip_px(short,pxo):
        # выход хуже: short продаёт (получает ниже), long покупает обратно (выше) -> доход меньше
        return pxo*(1-SLIP) if short else pxo*(1+SLIP)
    def slip_en(short,e):
        # вход хуже: short входит продажей (ниже цена = меньше доход), long покупкой (выше = меньше)
        return e*(1-SLIP) if short else e*(1+SLIP)
    # o=(strat,pair,i1,en,st,ex,short,nom)
    max_util=0.0
    ema_eq=START   # вариант 3: сглаженное eq
    k=2.0/(EWMA+1.0) if EWMA>0 else 0.0
    cur_day=None; day_open=START; halted=False; halts=0
    for i in range(len(grid)):
        max_util=max(max_util, mu/eq if eq>0 else 0)
        emod = START + REINV*(eq-START)   # рабочий капитал при частичном реинвесте
        if EWMA>0: emod = START + REINV*(ema_eq-START)   # вариант 3: от сглаженного eq
        if CAP>0 and emod>START*CAP: emod=START*CAP   # кап роста базы (вариант 2)
        keep=[]
        for o in op:
            strat,pair,i1,en,st,ex,short,nom=o
            if i>=i1:
                pxo=ex if ex>0 else pxg[pair][i]   # ex>0: фиксированный выход (грид); иначе рыночный (фибо)
                pnl=nom*close_pnl(short,en,slip_px(short,pxo)); eq+=pnl; spnl[strat]+=pnl
                if os.environ.get('DBG3') and not np.isfinite(pnl):
                    print('DBG3 close-nan',strat,pair,i1,'i',i,'en',en,'st',st,'ex',ex,'short',short,'nom',nom,'pxo',pxo,'eq',eq)
                    sys.exit(0)
                wins+=pnl>0; lost+=pnl<0; mu-=nom/LEV; pexp[pair]-=nom; exi+=1
            else:
                keep.append(o)
        # стоп-проверка для ещё открытых (только у тех, кто держит до конца сессии без фикс. ex)
        newkeep=[]
        for o in keep:
            strat,pair,i1,en,st,ex,short,nom=o
            if ex>0:
                newkeep.append(o); continue   # грид: схлопнут детектором, стоп на i1 уже учтён
            pxo=pxg[pair][i]
            hit = (pxo<=st) if not short else (pxo>=st)
            if hit:
                pnl=nom*close_pnl(short,en,slip_px(short,st)); eq+=pnl; spnl[strat]+=pnl
                wins+=pnl>0; lost+=pnl<0; mu-=nom/LEV; pexp[pair]-=nom; stophits+=1
            else:
                newkeep.append(o)
        op=newkeep
        # --- дневной стоп-кран: база = eq на открытие дня (prev bar), проверка по MTM ---
        d=int(grid[i]//86400)
        if d!=cur_day:
            cur_day=d; halted=False; day_open=eqarr[i-1] if i>0 else START
        if DSP>0 and not halted and op:
            mtm=eq+sum(nom*close_pnl(sh,en,pxg[pr][i]) for _,_p,_i1,en,_st,_ex,sh,nom in op for pr in [_p])
            if mtm<=day_open*(1-DSP):
                for _,_p,_i1,en,_st,_ex,sh,nom in op:
                    pnl=nom*close_pnl(sh,en,slip_px(sh,pxg[_p][i])); eq+=pnl; spnl[_]+=pnl
                    wins+=pnl>0; lost+=pnl<0; exi+=1
                op=[]; mu=0.0; pexp={}; halted=True; halts+=1
        for t in (obi.get(i,[]) if not halted else []):
            strat,pair,i0,i1,en,st,ex,short=t
            if i1<=i or en<=0: continue
            sd=abs(st-en)/en
            if sd<=0: continue
            risk=RF if strat=='fibo' else RG
            base_e = START + REINV*(eq-START) if not NOCOMP else START
            nom=emod*risk/sd
            if symcap>0:                      # бюджет на символ = риск ОДНОЙ сделки
                budget=emod*risk/sd; used=pexp.get(pair,0.0)
                if used>=budget*(1-1e-9): skip+=1; continue
                if used+nom>budget: nom=budget-used; scal+=1
            if mu+nom/LEV>emod: skip+=1; continue
            mu+=nom/LEV; pexp[pair]=pexp.get(pair,0.0)+nom; op.append((strat,pair,i1,slip_en(short,en),st,ex,short,nom)); fil+=1
        pnl=0.0
        for o in op:
            strat,pair,i1,en,st,ex,short,nom=o
            pk=pxg[pair][i]
            if not np.isfinite(pk):
                import traceback; print('DBG3 pxg nan',strat,pair,'i',i,'/len',len(grid)); sys.exit(0)
            pnl+= nom*close_pnl(short,en,pk)
        if eq>0: max_util=max(max_util, mu/eq)
        eqarr[i]=eq+pnl
        if EWMA>0: ema_eq = k*eq + (1-k)*ema_eq   # вариант 3: сглаживание фактическим eq
    peak=np.maximum.accumulate(eqarr); dd=((eqarr-peak)/peak).min()
    ret=(eqarr[-1]/eqarr[0]-1)*100
    # вклад стратегии = закрытый pnl + MTM её открытых на последнем баре
    rem={'fibo':0.0,'grid':0.0}
    for o in op:
        strat,pair,i1,en,st,ex,short,nom=o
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
          f'stops={stophits} exits={exi} WR={wr:.1f}% ret={ret:+.1f}% MaxDD={dd*100:.2f}% max_util={max_util*100:.0f}%'+(f' symcap={symcap} scal={scal}' if symcap>0 else '')+(f' dstop={DSP:.3f} halts={halts}' if DSP>0 else ''))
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
    RF=float(os.environ.get('RISK_F','0.003'))
    RG=float(os.environ.get('RISK_G','0.0015'))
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
