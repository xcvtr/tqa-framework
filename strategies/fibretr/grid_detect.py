"""fibretr-grid — грид-детектор на сильных импульсах (порт из research/h6-fibretr).

Каузальный грид-детектор: события импульсов (rat из config) генерирует
strategies.fibretr.detect (тот же, что Cache.events в sweep_fon_fibretr_v2),
затем поверх — вход на откате: для LONG-импульса (side==1) level = hh - rr*move,
вход при касании уровня (hi>=lev and lo<=lev) в окне [t+1, t+1+win); stop = entry + sa*a_ent,
tp = entry - dep*move; SHORT — зеркально (level = ll + rr*move, stop = entry - sa*a_ent, tp = entry + dep*move).

Выход (TP/стоп) в детекторе не генерирует событие — только вход-уровень lev, stop и tp цены.
Исполняющий слой закрывает позицию по факту касания.

Формулы (восстановлены из research grid_mtm_amp.grid_trades, err=0.0):
  move      = hh - ll
  a_t       = atr[t] if finite>0 and >0 else move/max(rat, 1e-9)
  a_ent     = atr[j0] if finite>0 and >0 else a_t
  lev (LONG)  = hh - rr*move;  lev (SHORT) = ll + rr*move
  stop (LONG) = entry + sa*a_ent; stop (SHORT) = entry - sa*a_ent
  tp  (LONG)  = entry - dep*move;  tp  (SHORT) = entry + dep*move

Параметры (config dict, дефолты CONF): rat=8.0, rr=0.1, sa=3.0, dep=0.5 (win=480, wout=480).

Anti-look-ahead: вход ищется только на барах после t (окно [t+1, t+1+win));
событие известно по закрытию бара t. Детектор чистый: numpy + strategies.fibretr.detect
(проверяется tests/test_detector_selfsufficient.py — запрещены broker/position/БД).

Публичный API:
  grid_detect(bars, config) -> list[dict]   — события-ожидания входа (не исполненные)
  check_fill(event, bar_hi, bar_lo, ts=None) -> 'enter' | 'none'
"""

from __future__ import annotations

from datetime import datetime, timezone

import numpy as np

from strategies.fibretr.detect import (
    DEFAULT_PARAMS,
    _to_dt,
    atr_series,
    detect as _fibretr_detect,
    session_end,
    session_of,
)

# Дефолты канона грида (CONF из research grid_mtm_amp.py)
CONF = {
    'rat': 8.0,   # порог move/ATR для сильного импульса
    'rr': 0.1,    # откос уровня от импульса (fraction)
    'sa': 3.0,    # стоп = entry +- sa * atr_in
    'dep': 0.5,   # TP = entry -/+ dep * move
    'win': 480,   # окно поиска входа после импульса (баров)
    'wout': 480,  # окно поиска выхода (баров) — задаётся исполняющему слою
}


def _grid_events(bars: list[dict], rat: float) -> list[tuple]:
    """События импульсов из strategies.fibretr.detect (порог rat из config).

    Вернет список (t, direction, hh, ll) — как Cache.events(rat) в research
    (sweep_fon_fibretr_v2.Cache): индекс закрытия импульса t, направление, hh/ll окна.
    """
    p = {**DEFAULT_PARAMS, 'rat': float(rat), 'atr_n': 14, 'entry': 'both'}
    out = []
    for ev in _fibretr_detect(bars, p):
        t = int(ev['idx_impulse'])
        if t >= len(bars) - 1:
            continue
        hh = float(ev['hh'])
        ll = float(ev['ll'])
        if hh - ll <= 0:
            continue
        out.append((t, ev['direction'], hh, ll))
    return out


def grid_detect(bars: list[dict], config: dict) -> list[dict]:
    """Грид-детектор: события-ожидания входа на откате после сильного импульса.

    Для каждого импульса (events из fibretr detect с rat из config) вычисляет
    вход-уровень lev, stop и tp, затем ищет касание lev в окне [t+1, t+1+win).

    Возвращает список событий для движка (вход-уровень lev, stop и tp цены хранятся
    в событии; j0 — индекс бара входа или None):
      idx_impulse   — индекс бара t, когда импульс закрылся
      direction     — 'LONG' | 'SHORT'
      hh, ll        — max high / min low окна импульса
      level_enter  — lev (hh - rr*move для LONG, ll + rr*move для SHORT)
      stop_price   — entry +- sa*a_ent
      tp_price     — entry -/+ dep*move
      sess_end_ts  — datetime naive UTC конец сессии (выход)
      sess, day    — сессия/день (UTC, 0/1/2)
      move, atr, rr, sa, dep, rat, win, wout — параметры события/конфига
      j0            — индекс бара входа (None, если касания не было в окне)

    Anti-look-ahead: вход ищется только на барах после t; событие известно по
    закрытию бара t. Выход (TP/стоп) делает исполняющий слой по факту касания.
    """
    if not bars:
        return []
    p = {**CONF, **(config or {})}
    rat = float(p.get('rat', CONF['rat']))
    rr = float(p.get('rr', CONF['rr']))
    sa = float(p.get('sa', CONF['sa']))
    dep = float(p.get('dep', CONF['dep']))
    win = int(p.get('win', CONF['win']))
    wout = int(p.get('wout', CONF['wout']))

    atr = atr_series(bars, int(p.get('atr_n', DEFAULT_PARAMS.get('atr_n', 14))))
    out: list[dict] = []
    for (t, d, hh, ll) in _grid_events(bars, rat):
        move = hh - ll
        a = float(atr[t]) if t < len(atr) else float('nan')
        if not np.isfinite(a) or a <= 0:
            a = move / max(rat, 1e-9)
        side = 1 if d == 'LONG' else -1
        if side == 1:
            lev = hh - rr * move
        else:
            lev = ll + rr * move
        j0 = None
        for j in range(t + 1, min(t + 1 + win, len(bars))):
            b = bars[j]
            if float(b['hi']) >= lev and float(b['lo']) <= lev:
                j0 = j
                break
        if j0 is None:
            continue                      # нет касания в окне -> нет входа
        entry = lev
        a_ent = float(atr[j0]) if j0 < len(atr) else float('nan')
        if not np.isfinite(a_ent) or a_ent <= 0:
            a_ent = a
        stop = entry + sa * a_ent if side == 1 else entry - sa * a_ent
        tp = entry - dep * move if side == 1 else entry + dep * move
        end_dt = session_end(bars[t].get('ts'))
        if end_dt is None:
            continue
        dt_t = _to_dt(bars[t].get('ts'))
        out.append({
            'idx_impulse': int(t),
            'direction': d,
            'hh': float(hh),
            'll': float(ll),
            'level_enter': float(lev),
            'stop_price': float(stop),
            'tp_price': float(tp),
            'sess_end_ts': end_dt,
            'sess': int(session_of(bars[t].get('ts'))),
            'day': str(dt_t.date().isoformat()) if dt_t is not None else '',
            'move': float(move),
            'atr': float(a),
            'rr': float(rr),
            'sa': float(sa),
            'dep': float(dep),
            'rat': float(rat),
            'win': int(win),
            'wout': int(wout),
            'j0': int(j0),
            'side': side,
        })
    out.sort(key=lambda e: e['idx_impulse'])
    return out


def check_fill(event: dict, bar_hi: float, bar_lo: float, ts=None) -> str:
    """Сработал ли вход на баре: 'enter' | 'none'.

    Грид-детектор ждёт касания уровня отката: hi>=lev and lo<=lev
    (уровень lev лежит внутри диапазона бара — бар коснулся уровня).
    """
    lev = float(event['level_enter'])
    hi = float(bar_hi)
    lo = float(bar_lo)
    hit = hi >= lev and lo <= lev
    return 'enter' if hit else 'none'


if __name__ == '__main__':
    # Самотест: детерминированный паритет с research (grid_mtm_amp.grid_trades + sweep Cache).
    import os
    import sys

    sys.path.insert(0, '/home/user/projects/tqa-f')
    sys.path.insert(0, '/home/user/projects/tqa-f/research/h6-fibretr')

    os.environ['PRES_YEAR'] = '2026'

    from grid_mtm_amp import grid_trades as _grid_trades
    from sweep_fon_fibretr_v2 import Cache as _Cache
    from strategies.trend_sma.data_provider import load_ticker_bars as _load_bars

    _C = _Cache('eurusd')
    _trades = _grid_trades(_C, 8.0, 0.1, 3.0, 0.5)          # research: (pair,j0,ej,entry,stop,ex,side)
    _bars = _load_bars('eurusd', '2026-01-01', '2026-12-31')
    _evs = grid_detect(_bars, dict(rat=8.0, rr=0.1, sa=3.0, dep=0.5))   # канон фреймворка

    _n_ref = len(_trades)
    _n_mine = len(_evs)
    _parity = _n_mine == _n_ref
    _entries_ref = sorted((round(float(t[3]), 8), round(float(t[4]), 8)) for t in _trades)
    _entries_mine = sorted((round(float(e['level_enter']), 8), round(float(e['stop_price']), 8))
                            for e in _evs)
    _entries_ok = _entries_ref == _entries_mine
    print(f'grid_detect self-test: mine={_n_mine} research={_n_ref} parity={_parity} entries_match={_entries_ok}')
    if not _parity or not _entries_ok:
        print('REF entries:', _entries_ref[:20])
        print('MINE entries:', _entries_mine[:20])
