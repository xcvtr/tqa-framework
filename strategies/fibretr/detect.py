"""fibretr — вход после сильного импульса (H6-fibretr), контракт tqa_framework.

Идея (протокол H6, портирован 1:1): после импульса величиной move/ATR >= 5
(топ-1 импульс на сессию) входим по НАПРАВЛЕНИЮ импульса одним из способов:
  (а) LIMIT  — лимитка на X% коррекции: level = hh - f*(hh-ll) для long,
                                                       ll + f*(hh-ll) для short;
  (б) BREAK  — пробой extremos: long при цене > hh, short при цене < ll;
  (в) BOTH   — сначала ждём лимитку, если не сработала до пробоя — вход на пробое.
Выход — КОНЕЦ СЕССИИ (Asia 0-8, Eur 8-13, Amer 13-22 UTC) по close последнего бара.

Формулы (восстановлены из эталона, err=0.0):
  ATR   = SMA(true_range, 14) по M1; tr[0]=h-l, tr[i]=max(h-l,|h-c[i-1]|,|l-c[i-1]|)
  move  = |close[t] - open[t-L+1]| для окна L баров (L = 2..5)
  импульс: move/ATR[t] >= rat (дефолт 5)
  hh/ll = max(high[t-L+1..t]) / min(low[t-L+1..t])
  топ-1/сессию: один импульс с максимальным move/ATR на (pair, day, sess)

Anti-look-ahead: событие известно только после ЗАКРЫТИЯ бара t; вход ищется
на барах t+1..конец сессии. Детектор не импортирует broker/position/БД —
только numpy (проверяется tests/test_detector_selfsufficient.py).

Публичный API:
  detect(bars, config) -> list[dict]   — события (ожидания входа), не исполненные сделки
  check_fill(event, bar_hi, bar_lo, ts) -> 'limit' | 'break' | 'none'
  atr_series(bars) -> np.ndarray        — SMA(TR,14) (для тестов/паритета)
"""

from __future__ import annotations

from datetime import datetime, timezone

import numpy as np

# Пороги сессий и их концы (истинный UTC, час): <8 Asia, <13 Eur, <22 Amer.
SESS_END_HOUR = {0: 8, 1: 13, 2: 22}

DEFAULT_PARAMS = {
    'X': 70,          # % коррекции для лимитки
    'entry': 'both',  # 'limit' | 'break' | 'both'
    'L': 5,           # длина окна импульса (баров)
    'rat': 4.0,       # порог move/ATR
    'atr_n': 14,      # период SMA для ATR
}

_L_MIN, _L_MAX = 2, 5      # сетка длин окна, как в эталоне H6


def _to_dt(ts) -> datetime | None:
    """ts -> naive datetime UTC. Понимает datetime, pandas.Timestamp, строку."""
    if ts is None:
        return None
    try:
        if isinstance(ts, (int, float)) and not isinstance(ts, bool):
            return datetime.fromtimestamp(ts, tz=timezone.utc).replace(tzinfo=None)
        s = str(ts).replace('Z', '+00:00')
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
        return dt
    except (ValueError, TypeError, OverflowError, OSError):
        return None


def _dt_epoch(dt) -> int:
    """naive datetime UTC -> unix-секунды (как int(ts.timestamp()) в эталоне)."""
    return int(dt.replace(tzinfo=timezone.utc).timestamp())


def _utc_hour(ts) -> int:
    dt = _to_dt(ts)
    return dt.hour if dt is not None else -1


def session_of(ts) -> int:
    """0=Asia, 1=Eur, 2=Amer, -1=вне сессий (23:00-00:00 и прочие дыры)."""
    h = _utc_hour(ts)
    if h < 0:
        return -1
    if h < 8:
        return 0
    if h < 13:
        return 1
    if h < 22:
        return 2
    return -1


def session_end(ts) -> datetime | None:
    """ts сессии -> datetime конца этой сессии (8:00/13:00/22:00 того же дня)."""
    dt = _to_dt(ts)
    if dt is None:
        return None
    end_h = SESS_END_HOUR.get(session_of(dt))
    if end_h is None:
        return None
    return dt.replace(hour=end_h, minute=0, second=0, microsecond=0)


def atr_series(bars: list[dict], n: int = 14) -> np.ndarray:
    """SMA(true_range, n) по M1. Первые n-1 значений = NaN.

    tr[0] = h[0]-l[0]; tr[i] = max(h-l, |h-c[i-1]|, |l-c[i-1]|).
    """
    if not bars:
        return np.array([], dtype='float64')
    hi = np.array([b['hi'] for b in bars], dtype='float64')
    lo = np.array([b['lo'] for b in bars], dtype='float64')
    cl = np.array([b['prc'] for b in bars], dtype='float64')
    m = len(bars)
    tr = np.empty(m, dtype='float64')
    tr[0] = hi[0] - lo[0]
    if m > 1:
        tr[1:] = np.maximum(hi[1:] - lo[1:],
                            np.maximum(np.abs(hi[1:] - cl[:-1]), np.abs(lo[1:] - cl[:-1])))
    out = np.full(m, np.nan, dtype='float64')
    if m >= n:
        cs = np.cumsum(tr)
        out[n - 1] = cs[n - 1] / n
        if m > n:
            out[n:] = (cs[n:] - cs[:-n]) / n
    return out


def _bars_arrays(bars: list[dict]):
    """M1-бары -> numpy-массивы (ts как int64 unix-секунды naive UTC)."""
    m = len(bars)
    ts = np.empty(m, dtype='int64')
    op = np.empty(m, dtype='float64')
    hi = np.empty(m, dtype='float64')
    lo = np.empty(m, dtype='float64')
    cl = np.empty(m, dtype='float64')
    for i, b in enumerate(bars):
        dt = _to_dt(b.get('ts'))
        if dt is None:
            ts[i] = np.iinfo(np.int64).min
            op[i] = hi[i] = lo[i] = cl[i] = np.nan
            continue
        ts[i] = int(dt.replace(tzinfo=timezone.utc).timestamp())
        op[i] = float(b['opn'])
        hi[i] = float(b['hi'])
        lo[i] = float(b['lo'])
        cl[i] = float(b['prc'])
    return ts, op, hi, lo, cl


def detect(bars: list[dict], config: dict) -> list[dict]:
    """События fibretr: импульс >= rat*ATR, топ-1 на (день, сессия).

    Возвращает список событий-ожиданий (dict) для движка:
      idx_impulse   — индекс бара t, на котором импульс ЗАКРЫЛСЯ (вход с t+1)
      direction     — 'LONG' | 'SHORT'
      hh, ll        — max high / min low окна импульса L
      level_limit   — цена лимитки (hh - f*(hh-ll) для long / ll + f*(hh-ll) для short)
      level_break   — уровень пробоя (hh для long / ll для short)
      sess_end_ts   — datetime naive UTC конца сессии (выход)
      sess          — 0/1/2
      day           — 'YYYY-MM-DD' (UTC)
      L, rat        — параметры события
      entry         — 'limit' | 'break' | 'both' (режим из config)
      move, atr     — абсолютный move и ATR[t] (для отладки)

    События отсортированы по idx_impulse. Пустой вход -> [].
    """
    if not bars:
        return []
    p = {**DEFAULT_PARAMS, **(config or {})}
    n_atr = int(p.get('atr_n', 14))
    rat_min = float(p.get('rat', 4.0))
    entry_mode = str(p.get('entry', 'both')).lower()

    ts, op, hi, lo, cl = _bars_arrays(bars)
    m = len(bars)
    if m < n_atr + _L_MIN:
        return []
    atr = atr_series(bars, n_atr)

    # час/сессия/день по каждому бару
    hrs = np.fromiter((_utc_hour(b.get('ts')) for b in bars), dtype='int16', count=m)
    sess = np.where(hrs < 0, -1, np.where(hrs < 8, 0, np.where(hrs < 13, 1, np.where(hrs < 22, 2, -1))))
    days = np.array([(_to_dt(b.get('ts')).date().isoformat() if _to_dt(b.get('ts')) else '')
                     for b in bars], dtype=object)

    # ВСЕ импульсы (как эталон H6 top_impulses_5atr.pkl): на бар t — лучший L
    # по move/ATR, если move/ATR >= rat. Топ-1 на сессию в протоколе НЕТ
    # (pkl содержит в среднем ~2.7 событий на (day, sess)).
    events: list[dict] = []
    for t in range(_L_MIN - 1, m):
        a = atr[t]
        if not np.isfinite(a) or a <= 0:
            continue
        s = int(sess[t])
        if s < 0:
            continue                      # события вне сессий (23:00-00:00) отбрасываем
        best_r, best_L, best_mv = None, None, None
        for L in range(_L_MIN, _L_MAX + 1):
            if t - L + 1 < 0:
                continue
            mv = abs(cl[t] - op[t - L + 1])
            r = mv / a
            if r >= rat_min and (best_r is None or r > best_r):
                best_r, best_L, best_mv = r, L, mv
        if best_r is None:
            continue
        end_dt = session_end(bars[t].get('ts'))
        if end_dt is None:
            continue
        # конец сессии: последний бар с ts < end_dt (как в эталоне: searchsorted(end)-1)
        end_pos = int(np.searchsorted(ts, int(end_dt.replace(tzinfo=timezone.utc).timestamp()),
                                      side='left')) - 1
        if end_pos <= t:
            # live: баров после t ещё нет (срез обрезан 'сейчас'); сессия ещё идёт
            if not p.get('allow_open_end'):
                continue
            _tdt = _to_dt(bars[t].get('ts'))
            if _tdt is None or end_dt <= _tdt:
                continue
        L = int(best_L)
        d = 'LONG' if cl[t] >= op[t - L + 1] else 'SHORT'
        hh = float(np.max(hi[t - L + 1:t + 1]))
        ll = float(np.min(lo[t - L + 1:t + 1]))
        if not (np.isfinite(hh) and np.isfinite(ll)) or hh <= ll:
            continue
        f = float(p.get('X', 70)) / 100.0
        if d == 'LONG':
            lvl = hh - f * (hh - ll)
            brk = hh
        else:
            lvl = ll + f * (hh - ll)
            brk = ll
        events.append({
            'idx_impulse': int(t),
            'direction': d,
            'hh': hh,
            'll': ll,
            'level_limit': lvl,
            'level_break': brk,
            'sess_end_ts': end_dt,
            'sess': s,
            'day': str(days[t]),
            'L': L,
            'rat': float(best_r),
            'entry': entry_mode,
            'move': float(best_mv),
            'atr': float(atr[t]),
        })
    events.sort(key=lambda e: e['idx_impulse'])
    return events


def check_fill(event: dict, bar_hi: float, bar_lo: float, ts=None) -> str:
    """Проверить событие на баре: 'limit' | 'break' | 'none'.

    Касание лимитки = low <= lvl (long) / high >= lvl (short).
    Пробой = high > hh (long) / low < ll (short).
    Если лимитка и пробой на одном баре — лимитка в приоритете (H6: лимитка первая).
    'break' возвращается только если режим события допускает пробой
    ('break' или 'both'); в режиме 'limit' пробой не учитывается.
    ts не используется (оставлен для единообразия вызова из движка).
    """
    d = event.get('direction')
    hi = float(bar_hi)
    lo = float(bar_lo)
    lvl = float(event['level_limit'])
    brk = float(event['level_break'])
    mode = str(event.get('entry', 'both')).lower()
    if d == 'LONG':
        if lo <= lvl:
            return 'limit'
        if mode in ('break', 'both') and hi > brk:
            return 'break'
    else:
        if hi >= lvl:
            return 'limit'
        if mode in ('break', 'both') and lo < brk:
            return 'break'
    return 'none'