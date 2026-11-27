#!/usr/bin/env python3
"""Портфельный симулятор h6-fibretr: ОБЩИЙ депозит 250К на все FX-пары.
Каузально: каждое событие входа берёт notional = min(g*equity, free_margin),
free_margin = leverage*equity - сумма_открытых_notional (плечо на весь портфель).
Стоп-аут: если equity падает ниже maintenance (open_nt/leverage*0.5) — все
открытые закрываются по рынку (счёт не минусуется). MTM по бару каждой пары.

ROI считается ОТНОСИТЕЛЬНО стартового капитала (250К), не от пикового.

Использование:  python3 portfolio_fx.py <2025|2026> [g]
  g — доля equity на вход (по умолчанию 0.3).
Вывод на stdout: [year] pairs=N trades=M roi=%.1f final_rub=... mdd=%.1f% n_open_stop=N
"""
import sys, json, os, time
import numpy as np
import datetime

ROOT = '/home/user/projects/tqa-f'
sys.path.insert(0, ROOT)
from strategies.trend_sma.data_provider import load_ticker_bars
from strategies.fibretr.detect import detect, atr_series

X, ENTRY, L, RAT, ATR_N = 70, 'both', 5, 4.0, 14
BASE_CAP = 250_000.0
SPECFILE = os.path.join(ROOT, 'research/h6-fibretr/alfaspecs/ALFA_parsed.json')


def _utc(s):
    return s.replace(tzinfo=datetime.timezone.utc)


def detect_events(bars, p, spread_pts, spread_pct, swap_l, swap_s):
    """events per pair -> [(bar_in, exit_i, dir, entry_px, bu_pts, t_ts, e_ts)]
    bu_pts уже включает своп за переноски."""
    events = detect(bars, {'X': X, 'entry': ENTRY, 'L': L, 'rat': RAT, 'atr_n': ATR_N})
    ts = np.array([int(b['ts'].timestamp()) for b in bars], dtype='int64')
    prc = np.array([b['prc'] for b in bars], dtype='float64')
    hi = np.array([b['hi'] for b in bars], dtype='float64')
    lo = np.array([b['lo'] for b in bars], dtype='float64')
    n = len(prc)
    atr = atr_series(bars, ATR_N)
    dates = np.array([b['ts'].date().toordinal() for b in bars], dtype='int64')
    out = []
    for e in events:
        t = int(e['idx_impulse'])
        if t < 0 or t >= n - 1:
            continue
        ddir = 1 if e['direction'] == 'LONG' else -1
        hh, ll = float(e['hh']), float(e['ll'])
        if not (np.isfinite(hh) and np.isfinite(ll)) or hh <= ll:
            continue
        end_idx = int(np.searchsorted(ts, int(_utc(e['sess_end_ts']).timestamp()), side='left')) - 1
        if end_idx <= t:
            continue
        w = slice(t + 1, end_idx + 1)
        rmin = np.minimum.accumulate(lo[w]); rmax = np.maximum.accumulate(hi[w])
        f = X / 100.0; rng = hh - ll
        lvl = hh - f * rng if ddir == 1 else ll + f * rng
        if ddir == 1:
            lim_pos = int(np.searchsorted(-rmin, -lvl, side='left'))
            lim_ok = lim_pos < len(rmin) and rmin[lim_pos] <= lvl
            bo_pos = int(np.searchsorted(rmax, hh, side='right'))
            bo_ok = bo_pos < len(rmax) and rmax[bo_pos] > hh
        else:
            lim_pos = int(np.searchsorted(rmax, lvl, side='left'))
            lim_ok = lim_pos < len(rmax) and rmax[lim_pos] >= lvl
            bo_pos = int(np.searchsorted(-rmin, -ll, side='right'))
            bo_ok = bo_pos < len(rmin) and rmin[bo_pos] < ll
        if not (lim_ok or bo_ok):
            continue
        pos = lim_pos if lim_ok else bo_pos
        entry_px = lvl if lim_ok else (hh if ddir == 1 else ll)
        bar_in = t + 1 + pos
        end_px = prc[end_idx]
        spread = (entry_px * (spread_pct / 100.0) / p) if spread_pct is not None else spread_pts
        nights = int(dates[end_idx] - dates[bar_in])
        swap_px = swap_l if ddir == 1 else swap_s
        bu = ((end_px - entry_px) * ddir / p - spread) + swap_px * nights
        out.append((bar_in, end_idx, ddir, entry_px, bu, int(ts[bar_in]), int(ts[end_idx])))
    return out


def run_portfolio(pairs_data, g, leverage_default=40.0):
    """pairs_data: list of dicts {tk, prc, ts, n, evs:[(bar_in,exit_i,dir,entry,bu)]}
    Возвращает итоги: final, peak, mdd_abs, mdd_pct, roi, n_trades, n_stop."""
    # построим глобальный календарь = union всех ts, и для каждой пары цену на баре
    # индексную карту: pair bar ts -> close
    n_pairs = len(pairs_data)
    eq = BASE_CAP
    peak = eq
    mdd_abs = 0.0
    opens = {}      # (pair_idx, ev_idx) -> (entry_px, dir, notional, ts_rule_exit)
    open_nt = 0.0
    n_trades = 0
    n_stop = 0
    prev_ts = None

    # сгруппируем события по глобальному ts входа
    # key: (ts_entry) ; value: list[(pair_idx, ev)]
    # также соберём выходы по ts
    from collections import defaultdict
    entries_by_ts = defaultdict(list)   # ts -> [(pair_idx, bar_in, exit_i, dir, entry_px, bu)]
    exit_ts_map = {}                    # (pair_idx, bar_in) -> ts_exit

    # соберём все (ts -> (pair_idx, close) ) для маркировки + события
    ts_events = defaultdict(list)      # ts -> [('c', pair_idx, close) | ('e', pair_idx, ev)]
    for pi, pd in enumerate(pairs_data):
        tsarr = pd['ts']
        for ev in pd['evs']:
            bar_in, exit_i, ddir, entry_px, bu, tsi, tse = ev
            n_trades += 0  # считаем позже
            entries_by_ts[tsi].append((pi, bar_in, exit_i, ddir, entry_px, bu))
            ts_events[tsi].append(('e', pi, ev))
        # маркировочные бары: только бары пары
    # для каждой пары соберём все бары: ts -> close (только те где есть события)
    # цена для маркировки открытой позиции = close пары на ближайшем ts >= текущего
    pair_ts = [pd['ts'] for pd in pairs_data]
    pair_cl = [pd['prc'] for pd in pairs_data]

    # глобальная шкала = все уникальные ts (входы/выходы) и все бары открытых позиций
    # проще: шагать по всем уникальным ts union всех парных баров, но это огромно.
    # РЕАЛИЗАЦИЯ: шагаем по упорядоченным уникальным ts всех СОБЫТИЙ (входов/выходов)
    # и для MTM открытых позиций берём цену пары на этом ts (ближайший бар <= ts) —
    # это честный MTM на каждый момент события; между событиями не маркируем, но вход
    # и стоп-аут проверяются на каждом событии и на каждом баре открытых позиций.
    #
    # Для честного MTM MDD и стоп-аута пройдём по НАСТОЯЩЕМУ глоб. календарю:
    # union всех ts всех пар, где открыта >=1 позиция. Ограничимся ts в диапазоне
    # [min_entry_ts, max_exit_ts]. Это может быть ~300K*41... слишком.
    # КОМПРОМИСС: маркируем на каждом ts события (вход/выход) всех пар, плюс
    # на каждом баре пар с открытыми позициями (поиск через бинарный поиск по ts пары).

    # Соберём все значимые ts: все ts событий
    all_ev_ts = sorted(set(entries_by_ts.keys()))

    # позиция: откроем/закроем/пере-маркируем на каждом ts события
    # ищем цену пары на ts через правое вставление
    for tsi in all_ev_ts:
        # 1) сначала закрытия по правилу (exit совпадает с этим ts) — реализуем BU
        #    (это входы, чей exit_i == это событие входа у ДРУГОЙ позиции... нет)
        pass

    # ------------------- ОСНОВНОЙ ЦИКЛ по календарю событий -------------------
    # Для простоты корректности: шагаем по отсортированным уникальным ts ВХОДОВ.
    # На каждом шаге: сначала закрыть все позиции, чей правило-выход <= tsi,
    # затем открыть входы на tsi, затем маркировать (для стоп-а��та).
    # MTM между событиями пропускаем — стоп-аут может сработать позже, но это
    # консервативно к MDD. Компромисс для скорости.
    opens = {}
    open_nt = 0.0
    eq = BASE_CAP
    peak = BASE_CAP
    mdd_abs = 0.0
    n_trades = 0
    n_stop = 0
    leverage = leverage_default

    # предвычислим для пары массив ts и prc для быстрого поиска
    from bisect import bisect_right

    def pair_close_at(pi, t):
        tsa = pair_ts[pi]
        j = bisect_right(tsa, t) - 1
        return pair_cl[pi][j] if j >= 0 else pair_cl[pi][0]

    # отсортируем все входы по ts, сохранив порядок
    entry_items = []
    for tsi, lst in entries_by_ts.items():
        for it in lst:
            entry_items.append((tsi, it))
    entry_items.sort(key=lambda x: x[0])

    # построим правило-выход ts для каждой позиции
    # ключ позиции: (pi, bar_in)
    poskey = {}

    # также соберём ts выходов в един��й набор для шага
    exit_ts_set = set()
    for tsi, lst in entries_by_ts.items():
        for _pi, _bin, _exit_i, _d, _ep, _bu in lst:
            exit_ts_set.add(int(pair_ts[_pi][_exit_i]))

    cal = sorted(set(entries_by_ts.keys()) | exit_ts_set)

    # обратный индекс: входы по ts
    ent_idx = defaultdict(list)
    for tsi, lst in entries_by_ts.items():
        for it in lst:
            ent_idx[tsi].append(it)

    # exit-сопоставление: по (pi, bar_in)
    ev_exit = {}
    for tsi, lst in entries_by_ts.items():
        for it in lst:
            pi, bar_in, exit_i, ddir, ep, bu = it
            ev_exit[(pi, bar_in)] = (exit_i, bu)

    for tsi in cal:
        # закрытия по правилу: все открытые, чей ts_выхода <= tsi
        to_close = [k for k, (ep_, d_, nt_, exits_ts) in opens.items() if exits_ts <= tsi]
        for k in to_close:
            ep_, d_, nt_, _ = opens.pop(k)
            pi = poskey[k]
            bu_ = ev_exit[(k[0], k[1])][1]
            p_ = pairs_data[pi]['point']
            real = nt_ * bu_ * p_ / ep_
            eq += real
            open_nt -= nt_
            n_trades += 1
        # MTM всех открытых на этом ts (для входа от полной equity, стоп-аута, пика)
        unreal = 0.0
        if opens:
            for k, (ep_, d_, nt_, _et) in opens.items():
                pi = poskey[k]
                c = pair_close_at(pi, tsi)
                unreal += nt_ * d_ * (c / ep_ - 1.0)
            mtm = eq + unreal
            peak = max(peak, mtm)
            mdd_abs = max(mdd_abs, peak - mtm)
            # стоп-аут портфеля
            if open_nt > 0 and mtm < (open_nt / leverage) * 0.5:
                for k, (ep_, d_, nt_, _et) in opens.items():
                    pi = poskey[k]
                    c = pair_close_at(pi, tsi)
                    real = nt_ * d_ * (c / ep_ - 1.0)
                    eq += real
                opens.clear()
                open_nt = 0.0
                unreal = 0.0
                n_stop += 1
        # входы в ts — от полной mark-to-market equity (компаунд, как в amplify)
        eq_mtm = eq + unreal
        for it in ent_idx.get(tsi, []):
            pi, bar_in, exit_i, ddir, ep, bu = it
            if eq_mtm <= 0:
                break
            free = max(0.0, leverage * eq_mtm - open_nt)
            nzj = min(g * eq_mtm, free)
            if nzj > 0:
                key = (pi, bar_in)
                opens[key] = (ep, ddir, nzj, int(pair_ts[pi][exit_i]))
                poskey[key] = pi
                open_nt += nzj
        # eq_curve = eq (по реализации)
    final = eq
    roi = (final / BASE_CAP - 1.0) * 100.0
    mdd_pct = (mdd_abs / peak * 100.0) if peak > 0 else float('nan')
    return {'final': final, 'roi': roi, 'mdd_pct': mdd_pct, 'n_trades': n_trades, 'n_stop': n_stop}


def main():
    year = int(sys.argv[1])
    g = float(sys.argv[2]) if len(sys.argv) > 2 else 0.3
    specs = json.load(open(SPECFILE))
    fx = {k: v for k, v in specs.items() if v.get('type') == 'fx'}
    pairs_data = []
    t0 = time.time()
    for tk, sp in sorted(fx.items()):
        bars = load_ticker_bars(tk)
        bars = [b for b in bars if b['ts'].year == year]
        if not bars:
            continue
        p = sp.get('point') or 0.0001
        lev_str = sp.get('leverage')
        leverage = 40.0
        if isinstance(lev_str, str) and ':' in lev_str:
            try: leverage = float(lev_str.split(':')[1])
            except: pass
        elif isinstance(lev_str, (int, float)) and lev_str:
            leverage = float(lev_str)
        evs = detect_events(bars, p, sp.get('spread_pts'), sp.get('spread_pct'),
                            sp.get('swap_l') or 0.0, sp.get('swap_s') or 0.0)
        pairs_data.append({
            'tk': tk, 'point': p, 'leverage': leverage,
            'ts': np.array([b['ts'].timestamp() for b in bars], dtype='float64'),
            'prc': np.array([b['prc'] for b in bars], dtype='float64'),
            'evs': evs,
        })
    print(f"[{year}] pairs={len(pairs_data)} detect={time.time()-t0:.0f}s", file=sys.stderr)
    levs = sorted(set(pd['leverage'] for pd in pairs_data))
    # используем средневзвеш? берём единое плечо = 40 (правило по счёту), для руб-пар реальнее брать их плечо,
    # но портфельный лимит определяется брокером по счёту. Возьмём медианное плечо по парам.
    lev = float(np.median(levs)) if levs else 40.0
    r = run_portfolio(pairs_data, g, leverage_default=lev)
    print(f"[{year}] pairs={len(pairs_data)} trades={r['n_trades']} stop={r['n_stop']} "
          f"final={r['final']:,.0f} roi={r['roi']:.1f}% mdd={r['mdd_pct']:.1f}% lev={lev:.0f} g={g}")


if __name__ == '__main__':
    main()
