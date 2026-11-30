#!/usr/bin/env python3
"""Кривая Ника Раджа для h6-fibretr портфеля (фибо + грид раздельно).

Скилл statistical-edge-selection: фильтр (winrate, avgR с издержками) кандидата
до дорогого бэктеста. R на сделку = close_pnl/sd (в кратах риска, Тарп),
sd = |stop-entry|/entry. nom сокращается -> R не зависит от сайзинга.

Реплицирует MTM-цикл и издержки из portfolio_backtest.run():
- вход: slip_en (цена хуже на SLIP)
- выход: slip_px (хуже на SLIP); грид по фикс exit_pr, фибо рыночно/по стопу.
Сделки берутся из тех же провайдеров (fibo_trades_unified, grid_trades_unified).

env: PRES_YEAR, PRES_PAIRS, SLIP (доля, def 0.0001 = 1bp).
Печатает для фибо/grid/портфеля: N сделок, winrate, avgR, EV~avgR (при ±1R),
взвешенный средний R, и порог безубытка (1-WR)/WR для сравнения.
"""
import os, sys, importlib, datetime
import numpy as np, pandas as pd
sys.path.insert(0, '/home/user/projects/tqa-f')
sys.path.insert(0, '/home/user/projects/tqa-f/research/h6-fibretr')

import fibretr_mtm_amp as FB
import grid_mtm_amp as GR
import sweep_fon_fibretr_v2 as SW

LEV = FB.LEV; START = FB.START
YEAR = int(os.environ.get('PRES_YEAR', '2026'))
TICKERS = (os.environ.get('PRES_PAIRS',
    'eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audjpy,chfjpy,eurgbp,eurjpy,gbpchf,gbpjpy').split(','))
SLIP = float(os.environ.get('SLIP', '0.0001'))

os.environ['PRES_YEAR'] = str(YEAR)


def grid_trades_unified():
    importlib.reload(SW)
    from sweep_fon_fibretr_v2 import Cache
    out = []
    for p in TICKERS:
        C = Cache(p)
        for (pair, j0, ej, entry, stop, ex, side) in GR.grid_trades(C, *GR.CONF):
            short = (side == 1)
            out.append((pair, int(C.ts_int[j0]), int(C.ts_int[ej]), float(entry), float(stop), float(ex), short))
    return out


def fibo_trades_unified():
    out = []
    for p in TICKERS:
        try:
            bars = FB.load_ticker_bars(p, f'{YEAR}-01-01', f'{YEAR}-12-31')
        except Exception:
            continue
        b15 = FB.resample(bars)
        for (pair, et, xt, en, st, hh, ll, side) in FB.make_events(p, b15):
            out.append((pair, int(et), int(xt), float(en), float(st), None, side == 's'))
    return out


def slip_px(short, pxo):
    return pxo * (1 - SLIP) if short else pxo * (1 + SLIP)


def slip_en(short, e):
    return e * (1 - SLIP) if short else e * (1 + SLIP)


def close_pnl(short, en, pxo):
    return ((pxo - en) / en) if not short else ((en - pxo) / en)


def run():
    fg = fibo_trades_unified(); gs = grid_trades_unified()
    rows = [('fibo',) + t for t in fg] + [('grid',) + t for t in gs]
    if not rows:
        print('no trades'); return
    df = pd.DataFrame(rows, columns=['strat', 'pair', 'ts_entry', 'ts_exit', 'entry', 'stop', 'exit_pr', 'short']) \
        .sort_values('ts_entry')
    prs = sorted(set(df['pair']))
    m1 = {}
    for p in prs:
        s = pd.to_datetime(df['ts_entry'].min(), unit='s').strftime('%Y-%m-%d')
        e = pd.to_datetime(df['ts_exit'].max(), unit='s').strftime('%Y-%m-%d')
        try:
            bars = FB.load_ticker_bars(p, s, e)
        except Exception:
            continue
        m1[p] = pd.DataFrame({'ts': [b['ts'].timestamp() for b in bars], 'px': [b['prc'] for b in bars]})
    grid = np.unique(np.concatenate([m1[p]['ts'].values.astype('int64') for p in prs]))
    grid = grid[(grid >= int(df['ts_entry'].min())) & (grid <= int(df['ts_exit'].max()))]
    px = {p: m1[p]['px'].values for p in prs}
    gi = {p: m1[p]['ts'].values.astype('int64') for p in prs}
    pxg = {p: px[p][np.clip(np.searchsorted(gi[p], grid, side='right') - 1, 0, len(px[p]) - 1)] for p in prs}
    tr = []
    for _, r in df.iterrows():
        i0 = int(np.searchsorted(grid, r['ts_entry'])); i1 = int(np.searchsorted(grid, r['ts_exit']))
        tr.append((r['strat'], r['pair'], i0, i1, r['entry'], r['stop'], r['exit_pr'], r['short']))
    obi = {}
    for t in tr:
        obi.setdefault(t[2], []).append(t)
    # R на закрытую сделку накапливается по стратегиям
    R = {'fibo': [], 'grid': []}
    op = []
    for i in range(len(grid)):
        keep = []
        for o in op:
            strat, pair, i1, en, st, ex, short, nom = o
            if i >= i1:
                pxo = ex if ex > 0 else pxg[pair][i]
                pnl = nom * close_pnl(short, slip_en(short, en), slip_px(short, pxo))
                sd = abs(st - en) / en if en else 0
                R[strat].append(pnl / (nom * sd) if (nom * sd) else 0.0)
            else:
                keep.append(o)
        newkeep = []
        for o in keep:
            strat, pair, i1, en, st, ex, short, nom = o
            if ex > 0:
                newkeep.append(o); continue
            pxo = pxg[pair][i]
            hit = (pxo <= st) if not short else (pxo >= st)
            if hit:
                pnl = nom * close_pnl(short, slip_en(short, en), slip_px(short, st))
                sd = abs(st - en) / en if en else 0
                R[strat].append(pnl / (nom * sd) if (nom * sd) else 0.0)
            else:
                newkeep.append(o)
        op = newkeep
        for t in obi.get(i, []):
            strat, pair, i0, i1, en, st, ex, short = t
            if i1 <= i or en <= 0:
                continue
            sd = abs(st - en) / en
            if sd <= 0:
                continue
            nom = START  # для R не важно — сокращается
            op.append((strat, pair, i1, slip_en(short, en), st, ex, short, nom))
    return R


def report(R):
    print(f'RADGE кривая (Nick Radge) YEAR={YEAR} SLIP={SLIP*100:.2f}bp  (в кратах риска, с издержками)')
    print(f'{"стратегия":<10}{"N":>6}{"winrate":>10}{"payoff":>8}{"EV(R)":>9}{"б/у payoff":>12}')
    for s in ('fibo', 'grid'):
        Rv = np.array(R[s])
        n = len(Rv)
        if n == 0:
            print(f'{s:<10}{0:>6} no trades'); continue
        w = Rv[Rv > 0]; l = Rv[Rv <= 0]
        wr = len(w) / n
        payoff = (w.mean() if len(w) else 0.0) / abs(l.mean()) if len(l) else float('inf')
        ev = Rv.mean()
        be = (1 - wr) / wr if wr > 0 else float('inf')
        verdict = 'ЗЕЛЁНАЯ' if payoff >= be else 'красная'
        print(f'{s:<10}{n:>6}{wr*100:>9.1f}%{payoff:>8.2f}{ev:>9.3f}{be:>12.2f}  {verdict}')
    allR = np.concatenate([R['fibo'], R['grid']]) if R else np.array([])
    if len(allR):
        w = allR[allR > 0]; l = allR[allR <= 0]
        wr = len(w) / len(allR)
        payoff = (w.mean() if len(w) else 0.0) / abs(l.mean()) if len(l) else float('inf')
        ev = allR.mean(); be = (1 - wr) / wr if wr > 0 else float('inf')
        verdict = 'ЗЕЛЁНАЯ' if payoff >= be else 'красная'
        print(f'{"портфель":<10}{len(allR):>6}{wr*100:>9.1f}%{payoff:>8.2f}{ev:>9.3f}{be:>12.2f}  {verdict}')
    print('Кривая Раджа: точка (winrate, payoff) в зелёной зоне при payoff > (1-winrate)/winrate. '
          'EV(R) = мат. ожидание в кратах риска на сделку. N>=400 для значимости.')


if __name__ == '__main__':
    report(run())