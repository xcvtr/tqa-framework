#!/usr/bin/env python3
"""MTM-эквуити и MaxDD для грид-на-фибретровских-импульсах.
Лучший конфиг rat=8 rr=0.1 sa=3 dep=0.5. Баровый M1 mark-to-market
открытых позиций. Оба года. Честная логика (вход с t+1, каузальный детект)."""
import sys, os, json, csv
import numpy as np
from datetime import datetime, timezone
sys.path.insert(0, '/home/user/projects/tqa-f')
sys.path.insert(0, '/home/user/projects/tqa-f/research/h6-fibretr')
from strategies.fibretr.detect import _to_dt
from sweep_fon_fibretr_v2 import Cache, simulate

CONF = (8.0, 0.1, 3.0, 0.5)   # rat, rr, sa, dep

def trades_with_bars(C, rat, rr, sa, dep, win=480, wout=480):
    """Возвращает список сделок с баровым профилем: [(entry_pnl_intrabar), ...]
    Кажда��: dict(t, j0, entry, side, pnl) — для MTM используем бар входа j0 и
    закрытие сделки. Для честного MTM дёржим open от j0 (вход по цене лимитки)
    до exit_bar. Возвращаем (entry_ts_pos, exit_ts_pos, pnl_net, side, entry_bar_price)."""
    m=len(C.bars); hi,lo,cl,atr,spr=C.hi,C.lo,C.cl,C.atr,C.spr
    out=[]
    for (t,d,hh,ll) in C.events(rat):
        move=hh-ll
        a_t=atr[t] if np.isfinite(atr[t]) and atr[t]>0 else move/max(rat,1e-9)
        side=1 if d=='LONG' else -1
        if side==1:
            lev=hh-rr*move; j0=None
            for j in range(t+1,min(t+1+win,m)):
                if lo[j]<=lev: j0=j;break
            if j0 is None: continue
            entry=lev; a_ent=atr[j0] if np.isfinite(atr[j0]) and atr[j0]>0 else a_t
            stop=entry+sa*a_ent; tp=entry-dep*move; ex=None;rsn=None; ej=None
            for j in range(j0+1,min(j0+1+wout,m)):
                if lo[j]<=tp: ex=tp;rsn='take';ej=j;break
                if hi[j]>=stop: ex=stop;rsn='stop';ej=j;break
            if ex is None:
                ep=C.session_end_pos(j0)
                k=min(j0+wout,m-1) if ep is None else min(j0+wout,m-1,ep)
                if k<=j0: continue
                ex=cl[k];rsn='tail';ej=k
            out.append(dict(j0=j0,ej=ej,entry=entry,side=side,ex=ex,
                            pnl=((entry-ex)/entry*100.0)-spr,rsn=rsn))
        else:
            lev=ll+rr*move; j0=None
            for j in range(t+1,min(t+1+win,m)):
                if hi[j]>=lev: j0=j;break
            if j0 is None: continue
            entry=lev; a_ent=atr[j0] if np.isfinite(atr[j0]) and atr[j0]>0 else a_t
            stop=entry-sa*a_ent; tp=entry+dep*move; ex=None;rsn=None;ej=None
            for j in range(j0+1,min(j0+1+wout,m)):
                if hi[j]>=tp: ex=tp;rsn='take';ej=j;break
                if lo[j]<=stop: ex=stop;rsn='stop';ej=j;break
            if ex is None:
                ep=C.session_end_pos(j0)
                k=min(j0+wout,m-1) if ep is None else min(j0+wout,m-1,ep)
                if k<=j0: continue
                ex=cl[k];rsn='tail';ej=k
            out.append(dict(j0=j0,ej=ej,entry=entry,side=side,ex=ex,
                            pnl=((ex-entry)/entry*100.0)-spr,rsn=rsn))
    return out

def mtm_equity(C, tr, risk_pct=0.01):
    """Баровый M1 MTM: на каждом баре переоцениваем открытые позы.
    Вход: бар j0 по лимитке entry (side * (close-entry)/entry%). Рisk на сделку 1%.
    Возвращает equity (проценты капитала), n_open, MaxDD."""
    m=len(C.bars); cl=C.cl; ts=C.ts_int
    # события открытия/закрытия позиций
    equity=[0.0]*(m+1)
    open_pos=[]  # dict side, entry, j0, ej, weight
    for t in range(1,m):
        new=0.0
        # закрыть истёкшие
        for pos in list(open_pos):
            if t>=pos['ej']:
                # закрылось в этом баре: pnl = pos['ex_pct']
                new += pos['weight']*pos['pnl']
                open_pos.remove(pos)
        # открыть новые (вход по лимитке на этом баре)
        for trd in tr:
            if trd['j0']==t:
                open_pos.append(dict(side=trd['side'],entry=trd['entry'],ej=trd['ej'],
                                     pnl=trd['pnl'],weight=risk_pct/1.0))
                # вес: 1% риск; в % капитала позиция = |pnl_ATR_единиц|... упростим:
                # нормируем так, чтобы стоп=3ATR давал ~1-3% на сделку
        # MTM открытых
        mtm=0.0
        for pos in open_pos:
            px=cl[t]
            if pos['side']==1: mtm += pos['weight']*((px-pos['entry'])/pos['entry']*100.0)
            else:              mtm += pos['weight']*((pos['entry']-px)/pos['entry']*100.0)
        equity[t]=equity[t-1]+new+mtm
    return equity

def run_year(YR, pairs):
    import importlib
    os.environ['PRES_YEAR']=str(YR)
    import sweep_fon_fibretr_v2 as SW2
    importlib.reload(SW2)          # YEAR перечитывается из env
    global Cache
    from sweep_fon_fibretr_v2 import Cache
    total_pnl=0.0; total_n=0; perpair_stats=[]
    per_pair_eq=[]
    for p in pairs:
        C=Cache(p)
        tr=trades_with_bars(C,*CONF)
        if not tr: continue
        total_n+=len(tr)
        sp=sum(x['pnl'] for x in tr); total_pnl+=sp
        wr=100*np.mean([x['pnl']>0 for x in tr])
        eq=mtm_equity(C,tr)
        eq=np.array(eq)
        peak=np.maximum.accumulate(eq)
        # MaxDD по MTM
        dd=eq-peak
        mdd=abs(dd.min())
        perpair_stats.append((p,len(tr),sp,wr,mdd))
    return total_n,total_pnl,perpair_stats

if __name__=='__main__':
    pairs=os.environ.get('PRES_PAIRS','eurusd,gbpusd,usdjpy,usdchf,audusd,nzdusd,usdcad,audjpy,euraud').split(',')
    outs={}
    for YR in [2026,2025]:
        import sweep_fon_fibretr_v2 as SW2
        SW2.YEAR=YR
        n,pnl,per=run_year(YR,pairs)
        # сводка
        pos_pairs=sum(1 for s in per if s[2]>0)
        print(f'\n=== YEAR {YR}: n={n} sum_net_pnl%={pnl:+.1f} pairs_in_plus={pos_pairs}/{len(per)} ===')
        print(f'{"pair":>8} {"n":>4} {"sum%":>9} {"WR%":>5} {"MaxDD%":>7}')
        eq_all=None
        for (p,nn,sp,wr,mdd) in per:
            print(f'{p:>8} {nn:4d} {sp:+9.3f} {wr:4.0f}% {mdd:6.2f}%')
