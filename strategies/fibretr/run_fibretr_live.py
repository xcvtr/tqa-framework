"""fibretr-live — инкрементальный live MTM-движок, бит-в-бит с research.

Единственный источник сделок — ИССЛЕДОВАТЕЛЬСКИЕ модули (паритет по построению):
    fibretr_mtm_amp.make_events(+resample)  -> фибо: (pair, ts_entry, ts_exit, entry, stop, hh, ll, side)
    grid_mtm_amp.grid_trades(Cache, CONF)   -> грид: (pair, j0, ej, entry, stop, ex, side)  [схлопнут, ex фикс]
  Семантика: фибо side='l'/'s' — факт. позиция; грид side=+1(LONG-импульс)->short, -1->long.

MTM-цикл — ТОЧНАЯ копия portfolio_backtest.run(): общий ГО mu=sum(nom/LEV)<=emod, компаунд
emod=START+REINV(eq-START)+CAP, приоритет фибо->грид, slippage SLIP, фибо стоп ПО ЦЕНЕ ЗАКРЫТИЯ
pxg (не hi/lo), грид — фикс. ex ровно на ej. Сделки и MTM пересобираются заново на каждый новый
закрытый бар (детерминировано и каузально) — паритет 1:1 с эталоном.

Параметры ТОЛЬКО из PG shared.strategies (name=fibretr, version=live, yaml). Исполнение через
ExchangeMT5 (lot=nom/1000); None -> dry-run.
"""
from __future__ import annotations
import os, sys, importlib, datetime, json, time
UTC = datetime.timezone.utc
import numpy as np
sys.path.insert(0, '/home/user/projects/tqa-f')
sys.path.insert(0, '/home/user/projects/tqa-f/research/h6-fibretr')

import fibretr_mtm_amp as FB          # noqa: E402
import grid_mtm_amp as GR            # noqa: E402
import sweep_fon_fibretr_v2 as SW    # noqa: E402
from tqa_f.data.forex_specs import SPECS  # noqa: E402  (контракт/пункт по паре — для лота)

DEFAULT_CFG = {
    "pairs": "eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,audjpy,chfjpy,eurjpy,gbpjpy,xauusd",
    "START": 2400.0, "REINV": 1.0, "CAP": 20.0, "SLIP": 0.0001, "LEV": 25.0,
    "risk_fibo": 0.003, "risk_grid": 0.0015, "PRIO": "fibo", "MAXLEV": 15.0,
    # канон research cp.024 (издержки/выход) — читается из PG, ключи обязаны быть здесь
    "SPREAD": 0.0, "SWAP": 0, "MINSD": 0.0, "XHOLD": 0,
    # стоп-кран (main._guard): 0 = выключен
    "daily_stop_pct": 0.0, "diff_halt_usd": 0.0,
    # тормоз DD от пика eq (компаунд): dd_prot — порог, dd_max — где риск=dd_floor, dd_floor=0 -> входы стоп
    "dd_prot": 0.0, "dd_max": 0.0, "dd_floor": 0.0,
    # трейлинг стопа (фибо): dist от экстремума в sd, act — порог активации; 0 = выкл
    "trail_k": 0.0, "trail_act": 1.0,
}


def load_cfg(pg=None, strat_name="fibretr", version="live"):
    merged = json.loads(json.dumps(DEFAULT_CFG))
    if not pg:
        return merged
    try:
        import psycopg2
        conn = psycopg2.connect(**pg)
        cur = conn.cursor()
        cur.execute("SELECT yaml FROM shared.strategies WHERE name=%s AND version=%s",
                    (strat_name, version))
        row = cur.fetchone()
        conn.close()
        if row and row[0]:
            c = row[0] if isinstance(row[0], dict) else json.loads(row[0])
            merged.update({k: v for k, v in c.items() if k in merged})
    except Exception as e:
        print(f"[cfg] PG недоступен, fallback DEFAULT_CFG: {e}", flush=True)
    return merged


class _GridCache:
    """Объект, совместимый с sweep_fon_fibretr_v2.Cache (нужен grid_mtm_amp.grid_trades)."""
    def __init__(self, p, bars, hi, lo, cl, atr, ts_int, spr, events, session_end_pos):
        self.p = p; self.bars = bars
        self.hi = hi; self.lo = lo; self.cl = cl; self.atr = atr
        self.ts_int = ts_int; self.spr = spr
        self.events = events; self.session_end_pos = session_end_pos


def _grid_events(bars, rat, detect, DEFAULT_PARAMS):
    """Cache.events(rat) — события сильных импульсов на барах. Каузально: использует
    только прошлые бары (idx_impulse и раньше), будущее НЕ требуется."""
    cfg = {**DEFAULT_PARAMS, 'rat': rat, 'atr_n': 14, 'entry': 'both'}
    evs = detect(bars, cfg)
    n = len(bars)
    evs2 = []
    for ev in evs:
        t = int(ev['idx_impulse'])
        if t >= n - 1: continue
        hh, ll = float(ev['hh']), float(ev['ll'])
        if hh - ll <= 0: continue
        evs2.append((t, ev['direction'], hh, ll))
    return evs2


def _ts_of(b) -> int:
    """ts бара -> int unix-секунды (datetime/int/str). naive = UTC (стандарт проекта)."""
    ts = b.get('ts') if isinstance(b, dict) else b
    if isinstance(ts, datetime.datetime):
        # naive .timestamp() берёт локальную зону (+08) → сдвиг 8ч и пустой grid
        return int((ts if ts.tzinfo else ts.replace(tzinfo=datetime.timezone.utc)).timestamp())
    if hasattr(ts, 'timestamp'):
        return int(ts.timestamp())
    if isinstance(ts, (int, float)):
        return int(ts)
    d = datetime.datetime.fromisoformat(str(ts).replace('Z', '+00:00'))
    return int((d if d.tzinfo else d.replace(tzinfo=datetime.timezone.utc)).timestamp())


def _grid_session_end(ts_int, ts, t, session_end):
    """Cache.session_end_pos(t): индекс последнего бара сессии или None."""
    end_dt = session_end(ts)
    if end_dt is None: return None
    import datetime
    ep = int(np.searchsorted(ts_int, int(end_dt.replace(tzinfo=datetime.timezone.utc).timestamp()), side='left')) - 1
    return ep if ep > t else None


def _eid(strat, pair, short, en, te=0) -> str:
    """Детерминированный id входа (12 hex) — стабилен между рестартами.
    te обязателен: два входа по одной цене иначе дают один id → второй мост
    отбивает «Already in position», а модель держит фантом (cp.022)."""
    import hashlib
    s = f"{strat}|{pair}|{'S' if short else 'L'}|{int(te)}|{float(en):.5f}"
    return hashlib.md5(s.encode()).hexdigest()[:12]


class _DryEx:
    def __init__(self): self.opens = 0; self.limits = 0
    def close_position(self, position=None): return True
    def get_positions(self): return []
    def open_position(self, **kw):
        self.opens += 1
        print(f"  [dry-open] {kw.get('symbol')} {kw.get('direction')} lot={kw.get('lot'):.3f}",
              flush=True)
    def place_limit(self, signal=None, quantity=0.0, expires_at=None):
        self.limits += 1
        print(f"  [dry-limit] {getattr(signal,'symbol',None)} {getattr(signal,'direction',None)} "
              f"@ {getattr(signal,'price',None)} lot={quantity:.3f}", flush=True)
        return True
    def cancel_limit(self, symbol=None, ref=None): return True


class LiveEngine:
    def __init__(self, cfg: dict, ex=None):
        self.cfg = cfg
        self.ex = ex if ex is not None else _DryEx()
        self.START = float(cfg["START"]); self.REINV = float(cfg.get("REINV", 1.0))
        self.eq_offset = 0.0  # баланс брокера − START: честный eq на cold start
        self.CAP = float(cfg.get("CAP", 0.0)); self.SLIP = float(cfg.get("SLIP", 0.0))
        # канон research (cp.024): спред на входе, свопы за ночи, отсев мелочи, выход через N минут
        # env приоритетнее PG (паритет-харнесс гоняет эталон через env, PG — прод-значения)
        self.SPREAD = float(os.environ.get("SPREAD", cfg.get("SPREAD", 0)) or 0)
        self.SWAP = int(os.environ.get("SWAP", cfg.get("SWAP", 0)) or 0)
        self.MINSD = float(os.environ.get("MINSD", cfg.get("MINSD", 0)) or 0)
        self.XHOLD = int(os.environ.get("XHOLD", cfg.get("XHOLD", 0)) or 0)
        self.LEV = float(cfg.get("LEV", 25.0)); self.RF = float(cfg.get("risk_fibo", 0.003))
        self.MAXLEV = float(cfg.get("MAXLEV", 0.0) or 0.0)  # кэп Σном ≤ MAXLEV·emod (0=выкл)
        # тормоз компаунда по MTM (как эталон portfolio_backtest): dd_prot → dd_max → dd_floor
        self.DDPROT = float(cfg.get("dd_prot", 0.0) or 0.0)
        self.DDMAX = float(cfg.get("dd_max", 0.0) or 0.0)
        self.DDFLOOR = float(cfg.get("dd_floor", 0.0) or 0.0)
        self.dd_mult = 1.0; self._peak_eq = 0.0
        self.eq_bal: float | None = None   # баланс брокера (без плавающего) — якорь модели
        self.RG = float(cfg.get("risk_grid", 0.0015)); self.PRIO = cfg.get("PRIO", "fibo")
        self.pairs = [p.strip() for p in str(cfg["pairs"]).split(",") if p.strip()]
        self.bars: dict[str, list[dict]] = {}
        # rolling-окно (дней): детекторы каузальны (ATR14 + L<=5 + окна входа/выхода 480 баров),
        # поэтому история старше ROLL_DAYS не нужна и даёт те же входы, что полный год — но в ~14x
        # быстрее пересборка и стабильная память (как папер: rolling-окно деплой−N дней).
        self.roll_days = int(os.environ.get("FOREX_ROLL_DAYS", "30"))
        self.recompute_count = 0
        self.reset()

    def reset(self):
        self.eq = self.START
        self.mtm = {"fibo": 0.0, "grid": 0.0}
        self.eq_full = self.START
        self.eq_model = self.START   # модельный MTM (как в бэктесте) — для сравнения, не для отчёта
        self.eq_broker: float | None = None        # факт брокера (equity из fx_top.mt5_account) — источник правды live
        self.desired: list = []
        self.pending: list = []      # лимитки на уровне отката (ещё не исполнены)
        self._sent_lim: dict = {}    # ref -> ts постановки
        self._lim_done: set = set()  # ref отработан (исполнен/снят) — не переставлять (иначе вход-стоп-вход цикл)
        self.exec_start_ts = 0   # сделки с te < этого момента НЕ исполняем (анти-догон, cp.024)
        self._reject: set = set()    # ENTER без тикета дольше TTL → снят из desired/MTM (janitor)
        self.cnt = {"fill": 0, "skip": 0, "stops": 0, "exits": 0}
        self.spnl = {"fibo": 0.0, "grid": 0.0}
        self.start_ts = None  # 0 -> реплей всей истории (паритет-тест); >0 -> эпоха исполнения (live cold start)
        self.booked: set = set()  # (strat,pair,entry_ts) уже исполненных в live сделок — переживает recompute
        self._fill_px: dict = {}  # (pair,dir) -> фактическая цена входа брокера (пересобирается каждый recompute)
        self._fill_eid: dict = {}  # eid -> факт. цена входа: переживает закрытие сделки в реплее

    def _refresh_fills(self):
        """Цены входа открытых позиций брокера. PnL/MTM модели считаем от них, а не от
        модельной цены: иначе live систематически оптимистичен на спред+латентность."""
        d = {}
        try:
            for p in self.ex.get_positions():
                px = float(p.entry_price or 0.0)
                if px > 0:
                    d[(p.symbol.lower(), p.direction)] = px
        except Exception:
            pass
        self._fill_px = d

    # ---------- сделки (источник правды: research) ----------
    def _fibo_trades(self):
        out = []
        for p in self.pairs:
            bars = self.bars.get(p)
            if not bars:
                continue
            b15 = FB.resample(bars)   # ТФ задаёт FB_TF (env), не хардкод M15
            for (pair, te, tx, en, st, hh, ll, side) in FB.make_events(p, b15):
                out.append(("fibo", pair, int(te), int(tx), float(en), float(st), 0.0, side == 's'))
        return out

    def _grid_cache(self, p):
        """Cache-эквивалент (sweep_fon_fibretr_v2.Cache) из накопленных self.bars[p].
        НЕ грузит CH повторно — те же атрибуты из того, что уже в памяти."""
        import json as _json
        from strategies.fibretr.detect import _to_dt, session_end, detect, DEFAULT_PARAMS
        from tqa_f.data.forex_specs import SPECS
        bars = self.bars.get(p)
        if not bars:
            return None
        b0 = bars[0]
        n = len(bars)
        hi = np.array([b['hi'] for b in bars]); lo = np.array([b['lo'] for b in bars])
        cl = np.array([b['prc'] for b in bars])
        tr = np.empty(n); tr[0] = hi[0] - lo[0]
        tr[1:] = np.maximum(hi[1:]-lo[1:], np.maximum(np.abs(hi[1:]-cl[:-1]), np.abs(lo[1:]-cl[:-1])))
        atr = np.full(n, np.nan); A = 14
        if n >= A:
            cs = np.cumsum(tr); atr[A-1] = cs[A-1]/A; atr[A:] = (cs[A:]-cs[:-A])/A
        def _ts_i(b):
            dt = b['ts'] if hasattr(b['ts'], 'timestamp') else _to_dt(b['ts'])
            return int(dt.replace(tzinfo=__import__('datetime').timezone.utc).timestamp())
        ts_int = np.array([_ts_i(b) for b in bars], dtype='int64')
        SC = SPECS.get(p); pt = SC[2] if SC else None
        spr = 0.0
        try:
            spec = _json.load(open('/home/user/projects/tqa-f/research/h6-fibretr/alfaspecs/ALFA_parsed.json'))
            sp = spec.get(p, {})
            if sp.get('spread_pct'): spr = float(sp['spread_pct'])
            elif sp.get('spread_pts') and pt: spr = float(sp['spread_pts']*pt)/max(float(np.median(cl)),1e-9)*100
        except Exception:
            pass
        ev_by_rat = {}
        def _events(rat):
            if rat in ev_by_rat: return ev_by_rat[rat]
            evs2 = _grid_events(bars, rat, detect, DEFAULT_PARAMS)
            ev_by_rat[rat] = evs2
            return evs2
        def _ses_end(t):
            return _grid_session_end(ts_int, bars[t].get('ts'), t, session_end)
        C = _GridCache(bars=bars, p=p, hi=hi, lo=lo, cl=cl, atr=atr,
                       ts_int=ts_int, spr=spr, events=_events, session_end_pos=_ses_end)
        return C

    def _grid_trades(self):
        # risk_grid=0: грид НЕ торгуется, но сделки обязаны существовать — эталон строит df из
        # fibo+grid, и порядок pandas-quicksort по ts_entry (а с ним раздача room внутри бара)
        # зависит от наличия grid-строк. Без них ENG даёт 1514 filled вместо 2307 (cp.028).
        from grid_mtm_amp import grid_trades, CONF
        out = []
        for p in self.pairs:
            try:
                C = self._grid_cache(p)  # из накопленных self.bars (без повторной загрузки CH)
            except Exception:
                continue
            if C is None:
                continue
            for (pair, j0, ej, entry, stop, ex, side) in grid_trades(C, *CONF):
                out.append(("grid", pair, int(C.ts_int[j0]), int(C.ts_int[ej]),
                            float(entry), float(stop), float(ex), (side == 1)))
        return out

    # ---------- MTM (1:1 portfolio_backtest.run) ----------
    def _eq_anchor(self, replay_eq: float) -> float:
        """live: реализованный eq = БАЛАНС брокера (без плавающего).

        Якорь на equity двойным счётом добавлял открытый PnL: eq_full = equity + mtm,
        и diff (= eq_full − equity) вырождался в чистый MTM → guard флэтил счёт на любом
        профите > diff_halt_usd (cp.025: HALT при +54 при живых позициях).
        """
        return self.eq_bal if (self.start_ts is not None and self.eq_bal is not None) else replay_eq + self.eq_offset

    def _run_mtm(self, trades) -> None:
        if not trades:
            # нет сделок в окне (напр. после сброса start_ts) — сбросить и статус позиций
            self.desired = []
            self._dump_args = ([], {}, 0)
            self._dump_positions([], {}, 0)
            return
        prs = sorted({t[1] for t in trades})
        _ts = _ts_of  # naive = UTC (иначе grid уезжает на 8ч назад и входы не филятся)
        # cold start: в live исполняем только сделки, открытые ПОСЛЕ эпохи запуска.
        # Сделки из пре-истории (до запуска) не исполняем и не компаундим в eq —
        # реальный счёт сброшен и не имеет реплеенного капитала. eq стартует с START.
        if self.start_ts is not None:
            trades = [t for t in trades if t[2] >= self.start_ts]
            # Реализм live: вход возможен только в момент, когда бар ещё торгуется.
            # Сделка, которая открылась И закрылась между двумя поллами, не могла быть
            # исполнена — иначе модель бухгалтерит PnL, которого у брокера нет (фантом).
            now_ts = max((int(b["ts"].replace(tzinfo=UTC).timestamp())
                          if hasattr(b["ts"], "replace") else int(b["ts"]))
                         for p in self.bars for b in self.bars[p][-1:]) if self.bars else 0
            kept = []
            for t in trades:
                k = (t[0], t[1], t[2])
                if k in self.booked or t[3] >= now_ts:   # уже взята или ещё открыта
                    self.booked.add(k); kept.append(t)
            trades = kept
            if not trades:
                self.eq = self._eq_anchor(self.START)
                self.mtm = {"fibo": 0.0, "grid": 0.0}
                self.eq_full = self.eq
                self.eq_model = self.eq
                self.desired = []
                self._dump_args = ([], {}, 0)
                self._dump_positions([], {}, 0)
                return

        te_min = min(t[2] for t in trades); tx_max = max(t[3] for t in trades)
        # эталон (portfolio_backtest.run:78-83): каждая пара грузится ТОЛЬКО в окне
        # [date(min ts_entry), date(max ts_exit)] — бары вне окна НЕ входят в gi/px/pxg.
        from datetime import datetime, timezone
        def _day_start(ts, mode):
            # mode 'en' -> 00:00 дня (включительно), 'ex' -> 23:59:59 дня (включительно)
            dt = datetime.fromtimestamp(ts, tz=timezone.utc)
            return int((dt.replace(hour=0, minute=0, second=0) if mode == 'en'
                        else dt.replace(hour=23, minute=59, second=59)).timestamp())
        s0 = _day_start(te_min, 'en'); e0 = _day_start(tx_max, 'ex')
        bars_win = {}
        for p in prs:
            if p not in self.bars:
                continue
            # бары в окне [s0, e0] (как load_ticker_bars(p, s, e) у эталона)
            bb = [b for b in self.bars[p] if s0 <= _ts(b) <= e0]
            bars_win[p] = bb
        # эталон: union ts ВСЕХ пар (в окне), затем фильтр [te_min, tx_max]
        all_ts = np.concatenate([np.array([_ts(b) for b in bars_win.get(p, [])], dtype="int64")
                                 for p in prs])
        grid = np.unique(all_ts)
        grid = grid[(grid >= te_min) & (grid <= tx_max)]
        self._grid = grid
        if len(grid) == 0:
            return
        gi = {p: np.array([_ts(b) for b in bars_win.get(p, [])], dtype="int64") for p in prs}
        px = {p: np.array([b["prc"] for b in bars_win.get(p, [])]) for p in prs}
        pxg = {}
        for p in prs:
            if len(px[p]) == 0 or len(gi[p]) == 0:
                continue
            idx = np.searchsorted(gi[p], grid, side="right") - 1
            pxg[p] = px[p][np.clip(idx, 0, len(px[p]) - 1)]
        pxh = {p: np.array([b["hi"] for b in bars_win[p]]) for p in pxg}
        pxl = {p: np.array([b["lo"] for b in bars_win[p]]) for p in pxg}
        for p in pxg:
            idx = np.searchsorted(gi[p], grid, side="right") - 1
            c = np.clip(idx, 0, len(pxh[p]) - 1)
            pxh[p] = pxh[p][c]; pxl[p] = pxl[p][c]
        # эталон (portfolio_backtest.run:75,88-94): строит df, sort_values('ts_entry'),
        # затем stable-sort по (i0, prio) => реальный порядок = (i0, prio, ts_entry)
        # с ТРЕТИЧНЫМ ключом, наследуемым из pandas sort_values('ts_entry')
        # (quicksort: при РАВНЫХ ts_entry переставляет порядок, НЕ сохраняя self.pairs).
        # Воспроизводим ТОЧНО: тот же pandas sort_values на тех же данных.
        import pandas as pd
        _df = pd.DataFrame(
            [(t[0], t[1], int(t[2]), int(t[3]), float(t[4]), float(t[5]),
              (None if t[6] is None else float(t[6])), bool(t[7])) for t in trades],
            columns=['strat', 'pair', 'ts_entry', 'ts_exit', 'entry', 'stop', 'exit_pr', 'short'],
        ).sort_values('ts_entry')
        tr = []
        for _, r in _df.iterrows():
            i0 = int(np.searchsorted(grid, r['ts_entry'])); i1 = int(np.searchsorted(grid, r['ts_exit']))
            if self.XHOLD > 0:      # канон cp.024: выход не по сессии, а через N минут
                i1 = min(i0 + self.XHOLD, len(grid) - 1)
            tr.append((r['strat'], r['pair'], i0, i1, r['entry'], r['stop'], r['exit_pr'], r['short']))
        first = "fibo" if self.PRIO == "fibo" else "grid"
        tr.sort(key=lambda x: (x[2], 0 if x[0] == first else 1))
        obi = {}
        for t in tr:
            obi.setdefault(t[2], []).append(t)
        self._obi = obi; self._tr = tr        # для парного дампа (parity-диагностика)
        if os.environ.get("PARDBG"):
            print("PARDBG grid=%d trades=%d obi=%d i1le0=%d" % (
                len(grid), len(trades), sum(len(v) for v in obi.values()),
                sum(1 for t in tr if t[3] <= t[2])), flush=True)
        eq = self.START; mu = 0.0; op = []
        # cnt — счётчики ЭТОГО прогона: recompute() пересчитывает историю с нуля,
        # без сброса filled растёт на каждом полле (ложный «фантом» в логе/мониторе).
        self.cnt = {"fill": 0, "skip": 0, "stops": 0, "exits": 0, "levcap": 0}
        def close_pnl(short, en, pxo):
            return ((pxo - en) / en) if not short else ((en - pxo) / en)
        def slip_px(short, pxo):
            return pxo * (1 - self.SLIP) if short else pxo * (1 + self.SLIP)
        def _spr(pair):
            from tqa_f.data.forex_specs import SPECS
            return SPECS[pair][3] * SPECS[pair][1]
        def slip_en(short, e, pair=None):
            e = e * (1 - self.SLIP) if short else e * (1 + self.SLIP)
            if self.SPREAD > 0 and pair:      # спред из SPECS, один раз на круг (вход хуже)
                _s = _spr(pair) * self.SPREAD
                e = e - _s if short else e + _s
            return e
        def _swap_rel(pair, short, en, t0, t1):
            """Своп в долях цены входа: pts*point/en за ночь, среда x3 (как эталон)."""
            if not self.SWAP or t1 <= t0:
                return 0.0
            import datetime as _dt
            from tqa_f.data.forex_specs import SPECS
            sp_ = SPECS[pair]; sw = sp_[6] if short else sp_[5]
            if sw == 0:
                return 0.0
            d = _dt.datetime.utcfromtimestamp(t0)
            nxt = _dt.datetime(d.year, d.month, d.day, 21, 0, 0)
            if nxt.timestamp() <= t0:
                nxt += _dt.timedelta(days=1)
            n = 0.0
            while nxt.timestamp() <= t1:
                n += 3.0 if nxt.weekday() == 2 else 1.0
                nxt += _dt.timedelta(days=1)
            return n * sw * sp_[1] / max(en, 1e-9)
        for i in range(len(grid)):
            # сайзинг — от ФАКТА брокера (balance), не от реплея: реплей пропускает/дорисовывает
            # сделки и завышает PnL на спреде/задержке (cp.014: +22 при факте −7).
            base = self.eq_broker if self.eq_broker else eq
            emod = self.START + self.REINV * (base - self.START)
            if self.CAP > 0 and emod > self.START * self.CAP:
                emod = self.START * self.CAP
            keep = []
            for o in op:
                strat, pair, i1, en, st, ex, short, nom = o[:8]
                enp = o[10] if len(o) > 10 and o[10] > 0 else en  # 10=факт. фил брокера
                if i >= i1:
                    pxo = ex if ex > 0 else pxg[pair][i]
                    pnl = nom * close_pnl(short, enp, slip_px(short, pxo))
                    if self.SWAP:
                        pnl += nom * _swap_rel(pair, short, enp, int(o[12] if len(o) > 12 else grid[o[11]]), int(grid[i]))
                    eq += pnl; self.spnl[strat] += pnl
                    if hasattr(self, "_exits"):
                        self._exits.append((strat, pair, _eid(strat, pair, short, en, o[11]),
                                            round(pxo, 8), round(pnl, 4), round(nom, 2),
                                            round(enp, 5), round(st, 5), int(i), int(i1)))
                        if getattr(self, "_exL", None) is not None:
                            self._exL.append((strat, pair, int(grid[i]), round(pxo, 8), "exit", round(en, 8), round(o[8], 8), round(o[9], 6)))
                    self.cnt["exits"] += 1; mu -= nom / self.LEV
                else:
                    keep.append(o)
            newkeep = []
            tk = float(self.cfg.get("trail_k") or 0); ta = float(self.cfg.get("trail_act") or 1.0)
            for o in keep:
                strat, pair, i1, en, st, ex, short, nom = o[:8]
                enp = o[10] if len(o) > 10 and o[10] > 0 else en  # 10=факт. фил брокера
                if ex > 0:
                    newkeep.append(o); continue
                # стоп-ордер срабатывает по проколу (интрабар), исполнение по уровню стопа = как live
                if ((pxl[pair][i] <= st) if not short else (pxh[pair][i] >= st)):
                    pnl = nom * close_pnl(short, enp, slip_px(short, st))
                    if self.SWAP:
                        pnl += nom * _swap_rel(pair, short, enp, int(o[12] if len(o) > 12 else grid[o[11]]), int(grid[i]))
                    eq += pnl; self.spnl[strat] += pnl
                    if hasattr(self, "_exits"):
                        self._exits.append((strat, pair, _eid(strat, pair, short, en, o[11]),
                                            round(st, 8), round(pnl, 4), round(nom, 2),
                                            round(enp, 5), round(st, 5), int(i), int(i1)))
                        if getattr(self, "_exL", None) is not None:
                            self._exL.append((strat, pair, int(grid[i]), round(st, 8), "stop", round(en, 8), round(o[8], 8), round(o[9], 6)))
                    self.cnt["stops"] += 1; mu -= nom / self.LEV
                else:
                    # трейлинг: ratchet вперёд по экстремуму бара, стоп применяется со след. бара
                    if tk > 0:
                        sdpx = o[8]
                        if not short:
                            b = max(o[9], pxh[pair][i]); o[9] = b
                            ns = max(st, b - tk * sdpx) if b - en >= ta * sdpx else st
                            if ns > st: o[4] = ns
                        else:
                            b = min(o[9] if o[9] > 0 else 1e18, pxl[pair][i]); o[9] = b
                            ns = min(st, b + tk * sdpx) if en - b >= ta * sdpx else st
                            if ns < st: o[4] = ns
                    if os.environ.get('TRDBG') and pair==os.environ['TRDBG'] and abs(en-float(os.environ['TREN']))<1e-6:
                        print('ENGTRD ts=%d i=%d st=%.6f best=%.6f hi=%.6f lo=%.6f o3=%.8f o4=%.6f o8=%.8f nop=%d' % (grid[i], i, st, o[9], pxh[pair][i], pxl[pair][i], o[3], o[4], o[8], len(op)))
                    newkeep.append(o)
            op = newkeep
            # тормоз компаунда по MTM (1:1 с эталоном): DD от пика eq → множитель риска 1..dd_floor.
            # Без этого live игнорировал dd_prot из PG (dd_mult никто не выставлял) — cp.027.
            self.dd_mult = 1.0
            if self.DDPROT > 0:
                _m = eq + sum(o[7] * close_pnl(o[6], (o[10] if len(o) > 10 and o[10] > 0 else o[3]), pxg[o[1]][i])
                              for o in op)
                self._peak_eq = max(self._peak_eq, _m)
                ddn = 1.0 - _m / self._peak_eq if self._peak_eq > 0 else 0.0
                if ddn > self.DDPROT:
                    _dm = self.DDMAX if self.DDMAX > self.DDPROT else 2 * self.DDPROT
                    self.dd_mult = max(self.DDFLOOR, 1.0 - (ddn - self.DDPROT) / (_dm - self.DDPROT))
                    self.cnt["brakes"] = self.cnt.get("brakes", 0) + 1
            for t in (obi.get(i, []) if getattr(self, "dd_mult", 1.0) > 0 else []):
                # t=(strat,pair,i0,i1,en,st,ex,short) — как эталон
                strat, pair, i1, en, st, ex, short = t[0], t[1], t[3], t[4], t[5], t[6], t[7]
                if i1 <= i or en <= 0:
                    continue
                sd = abs(st - en) / en
                if sd <= 0:
                    continue
                if self.MINSD > 0 and sd * en < self.MINSD * _spr(pair) * max(self.SPREAD, 1.0):
                    self.cnt["skip"] += 1; continue   # мелочь: стоп уже MINSD спредов (как эталон)
                risk = (self.RF if strat == "fibo" else self.RG) * getattr(self, "dd_mult", 1.0)
                # порядок операций как в эталоне: risk уже включает dd_mult (emod*risk/sd, а не ...*mult)
                nom = emod * risk / sd
                if self.MAXLEV > 0:              # кэп фактического плеча: защита от стопаута на тике
                    # live: кэп от баланса брокера (base фиксирован на бар — верно); replay: от eq,
                    # как эталон (base заморожен на начале бара → разошёлся бы на внутрибарных закрытиях)
                    room = self.MAXLEV * (self.eq_broker or eq) - mu * self.LEV
                    if room <= 0:
                        self.cnt["skip"] += 1; continue
                    if nom > room:
                        nom = room; self.cnt["levcap"] = self.cnt.get("levcap", 0) + 1
                if mu + nom / self.LEV > emod:
                    self.cnt["skip"] += 1; continue
                mu += nom / self.LEV
                _en0 = slip_en(short, en, pair)
                # стоп в БАРЕ ВХОДА (как эталон): бар i мог пробить st сразу после фила
                if ((pxl[pair][i] <= st) if not short else (pxh[pair][i] >= st)):
                    pnl = nom * close_pnl(short, _en0, slip_px(short, st))
                    eq += pnl; self.spnl[strat] += pnl
                    self.cnt["stops"] += 1; mu -= nom / self.LEV
                    if hasattr(self, "_exits"):
                        self._exits.append((strat, pair, _eid(strat, pair, short, en, int(t[2])),
                                            round(st, 8), round(pnl, 4), round(nom, 2),
                                            round(_en0, 5), round(st, 5), int(i), int(i1)))
                    continue
                op.append([strat, pair, i1, _en0, st, ex, short, nom,
                           abs(st - en), 0.0, 0.0, int(t[2]), int(grid[t[2]])])  # 8=sdpx,9=best,10=фил,11=i0,12=ts входа
                # вход уже когда-то видели открытым в live -> берём его факт. цену (иначе при
                # закрытии в реплее PnL посчитается от модельной и дрейф копится по спреду/сделку)
                op[-1][10] = self._fill_eid.get(_eid(strat, pair, short, en, int(t[2])), 0.0)
                if os.environ.get('TRDBG') and pair==os.environ['TRDBG'] and i < 40:
                    print('ENGOPEN ts=%d i=%d en=%.8f st=%.6f sdpx=%.8f nop=%d' % (grid[i], i, en, st, abs(st-en), len(op)))
                self.cnt["fill"] += 1
                if hasattr(self, "_fills"):
                    self._fills.append((strat, pair, i, round(en, 8)))
                if hasattr(self, "_opens"):   # [DBG] паритет-дамп входов (сравнение с REF TDUMP)
                    self._opens.append((strat, pair, int(grid[i]), round(en, 8), round(st, 8),
                                        bool(short), round(nom, 2), round(sd, 8),
                                        round(emod, 2), round(getattr(self, "dd_mult", 1.0), 4)))
        # MTM открытых на последнем баре (как эталон rem: close_pnl от pxg[last], без slip)
        for o in op:
            # 10 = факт. цена входа брокера; модель считает PnL/MTM от неё (live иначе оптимистичен
            # на спред+латентность). o[3] остаётся модельной — от неё eid, иначе позиция «теряется» (cp.014).
            if len(o) < 11:
                o.append(0.0)
            px = self._fill_px.get((o[1], "SHORT" if o[6] else "LONG"), 0.0)
            if px > 0:
                o[10] = px
                self._fill_eid[_eid(o[0], o[1], o[6], o[3], o[11])] = px
        mtm = {'fibo': 0.0, 'grid': 0.0}
        last = len(grid) - 1
        for o in op:
            strat, pair, i1, en, st, ex, short, nom = o[:8]
            enp = o[10] if o[10] > 0 else en
            if (strat, pair, short, _eid(strat, pair, short, en, o[11])) in self._reject:
                continue  # janitor: у брокера нет такой позиции — не держим её и в модели
            mtm[strat] += nom * close_pnl(short, enp, pxg[pair][last])
        # якорь на факт: offset = баланс брокера − START (ставится в main до посева)
        # live (start_ts задан): реализованный PnL = баланс брокера, а не сумма реплея —
        # реплей после рестарта заново «закрывает» сделки (стопы/выходы), которых брокер
        # не исполнял, и копит фантом (cp.021: +14.97 при diff_halt 50).
        # реплей-eq остаётся только для паритет-теста (FOREX_FULL_REPLAY, start_ts=None).
        self.eq = self._eq_anchor(eq)
        self.mtm = mtm
        self.eq_full = self.eq + mtm['fibo'] + mtm['grid']
        # eq_model = eq с якорем на баланс брокера (eq_offset): diff с equity = только расхождение MTM,
        # а не накопленный дрейф реплея (+22 на cp.014). eq_full остаётся для паритет-теста.
        self.eq_model = self.eq
        # желаемое состояние: открытые сделки на последнем баре (strat,pair,short,nom,en)
        # nom>=1: нулевые филы эталона (грид при RG=0, доливки по остатку room) не торгуются —
        # иначе max(v,STEP) в sync превратит их в мин-лот 0.01 (паритет сохраняется, риск нет).
        self.desired = [(o[0], o[1], o[6], o[7], o[3], int(o[11])) for o in op
                        if o[7] >= 1.0
                        and (o[0], o[1], o[6], _eid(o[0], o[1], o[6], o[3], o[11])) not in self._reject]
        self._pxg = pxg        # для диагностики паритета
        self._dump_args = (op, pxg, last)
        self._dump_positions(op, pxg, last)

    def dump_status(self):
        """Обновить .live_positions.json вне пересчёта (бары приходят раз в ~20 мин)."""
        a = getattr(self, "_dump_args", None)
        if a:
            self._dump_positions(*a)

    def _dump_positions(self, op, pxg, last):
        """Статус позиций для монитора. Трейл живёт ТОЛЬКО в модели (ratchet o[4]),
        брокерский SL статичен — в терминале трейла не видно, выход идёт через EXIT."""
        import json as _j
        tk = float(self.cfg.get("trail_k") or 0); ta = float(self.cfg.get("trail_act") or 1.0)
        out = []
        for o in op:
            strat, pair, _i, _en, st, _ex, short, nom = o[:8]
            _te = int(o[11]) if len(o) > 11 else 0
            if (strat, pair, short, _eid(strat, pair, short, _en, _te)) in self._reject:
                continue
            en = o[10] if len(o) > 10 and o[10] > 0 else _en
            px = pxg[pair][last]
            c = SPECS.get(pair, (100000,))[0]
            lot = nom / 100000.0 if c == 100000 else nom / (max(en, 1e-9) * c)
            out.append({"pair": pair, "side": "SHORT" if short else "LONG",
                        "lot": round(lot, 2), "entry": round(en, 5), "px": round(px, 5),
                        "stop": round(st, 5), "best": round(o[9] or px, 5),
                        "sdpx": round(o[8], 5), "act": round(ta * o[8], 5),
                        "trail": bool((st > en) if not short else (st < en)),
                        "trail_on": tk > 0})
        try:
            _p = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".live_positions.json")
            with open(_p, "w") as f:
                _j.dump({"ts": int(time.time()), "pos": out}, f)
        except Exception as _e:
            print(f"[pos] dump fail: {_e}", flush=True)

    def sync(self, ex, log=True):
        """Reconcile желаемое состояние (self.desired) с фактическим счётом MT5.
        1:1 по входам: ключ (пара, сторона, id входа) — у каждого входа своя позиция,
        свой тикет, свой выход. id входа детерминирован (strat|pair|side|ts) → стабилен
        между рестартами, мост пишет его в comment TQA-<id>.
        Возвращает список действий (str)."""
        from tqa_f.connector.exchange_base import Signal
        if not hasattr(self, "_sent"):
            self._sent = {}
        actions = []
        STEP, EPS = 0.01, 0.005
        def _rnd(x):
            return round(round(x / STEP) * STEP, 2)
        # ключ = (пара, сторона), БЕЗ eid: eid считается от цены входа, а окно детектора
        # сдвигается каждый poll → eid дрейфует и позиция «теряется» (бесконечные ENTER, cp.014)
        fact = {}  # (pair, dir) -> (lot, ticket, entry_price, ours)
        fact_pos = {}  # (pair, dir) -> [(qty, ticket, px)] — для частичных закрытий по тикетам
        fact_refs = set()
        for p in ex.get_positions():
            k = (p.symbol.lower(), p.direction)
            if getattr(p, "id", None):
                fact_refs.add(p.id)
            lot, tk, _px, _own = fact.get(k, (0.0, None, 0.0, False))
            # ours = у позиции есть наш eid (comment TQA-/ref из signals). Чужие позиции
            # (ручные/другой стратегии) не закрываем ни при каких условиях.
            fact[k] = (_rnd(lot + p.quantity), tk or p.ticket,
                       _px or float(p.entry_price or 0.0), _own or bool(p.id))
            fact_pos.setdefault(k, []).append((_rnd(p.quantity), p.ticket,
                                               float(p.entry_price or 0.0)))
        want, want_eid = {}, {}  # (pair, dir) -> lot / eid первого входа
        want_eids = {}           # (pair, dir) -> [eid всех входов] (для выбора неоткрытого)
        for strat, pair, short, nom, en, te in self.desired:
            d = "SHORT" if short else "LONG"
            k = (pair, d)
            _c = SPECS.get(pair, (100000,))[0]          # FX 100k; металлы 100/5000 oz
            _lot = nom / 100000.0 if _c == 100000 else nom / (max(en, 1e-9) * _c)
            want[k] = _rnd(want.get(k, 0.0) + _lot)
            _e = _eid(strat, pair, short, en, te)
            want_eid.setdefault(k, _e)
            want_eids.setdefault(k, []).append(_e)
        want = {k: max(v, STEP) for k, v in want.items()}
        if os.environ.get("FOREX_DEBUG_SYNC"):
            print(f"[dbg] want={sorted(('|'.join(k), v) for k, v in want.items())}", flush=True)
            print(f"[dbg] fact={sorted(('|'.join(k), v[0]) for k, v in fact.items())}", flush=True)
        # 0) janitor: сигнал ушёл, тикета нет дольше TTL (мост берёт только created_at < 30 мин)
        #    -> позиции не будет никогда; снимаем из желаемого, иначе фантомно живёт в MTM.
        _now = time.time()
        self._sent_ts = getattr(self, "_sent_ts", {})
        TTL = float(os.environ.get("FOREX_ENTER_TTL", "180"))
        for k, ts in list(self._sent_ts.items()):
            if k in want and _now - ts > TTL and fact.get(k, (0.0,))[0] <= EPS:
                # reject ПО ВХОДАМ (ключ MTM/desired = strat,pair,side,eid): иначе фантом
                # остаётся в MTM и раздувает diff → ложный HALT (cp.022)
                for _s, _p, _sh, _n, _e, _te in self.desired:
                    if (_p, "SHORT" if _sh else "LONG") == k:
                        self._reject.add((_s, _p, _sh, _eid(_s, _p, _sh, _e, _te)))
                self._sent.pop(k, None); self._sent_ts.pop(k, None)
                want.pop(k, None)
                actions.append(f"REJECT {k[0]} {k[1]}")
                log and print(f"[mt5] REJECT {k[0]} {k[1]} — нет тикета {TTL/60:.0f} мин, снят из модели", flush=True)
        # _reject хранит (strat,pair,short,eid): сравниваем проекцию, и только если ВСЕ
        # кандидаты ключа отклонены (иначе новая сделка по той же паре/стороне умрёт навсегда) (cp.025)
        for k in list(want):
            _es = want_eids.get(k, [])
            if _es and all(any((p, sh, e) == (k[0], k[1] == "SHORT", _e) for (_s, p, sh, e) in self._reject)
                           for _e in _es):
                want.pop(k, None)
        # дебаунс: желание должно продержаться FOREX_ENTER_DEBOUNCE poll'ов (по умолчанию 1 = как в bt;
        # 2 = старый анти-флап: rolling-окно дёргает сделки на границе и жжёт спред)
        self._wc = getattr(self, "_wc", {}); self._ac = getattr(self, "_ac", {})
        for k in list(want):
            self._wc[k] = self._wc.get(k, 0) + 1; self._ac[k] = 0
        for k in set(self._wc) | set(fact):   # fact: cold-start позиции тоже копят дебаунс
            if k not in want:
                self._wc[k] = 0; self._ac[k] = self._ac.get(k, 0) + 1
        # 1) закрыть позиции, которых нет в желаемом (или лишний объём) — по тикету.
        #    ЧУЖИЕ (eid, который модель никогда не видела — открыты до рестарта) НЕ трогаем:
        #    иначе cold-start выносит их в рынок и паритет 1:1 теряется (cp.014).
        self._known = getattr(self, "_known", set()) | set(want)
        for k, (qty, ticket, _px, ours) in fact.items():
            pair, d = k
            wl = want.get(k, 0.0)
            if qty - wl > EPS and ours and (wl > EPS or self._ac.get(k, 0) >= 2):
                # лишний объём может быть размазан по нескольким тикетам: закрываем по очереди,
                # пока не наберём дельту. Объём больше одного тикета брокер отвергнет (cp.026).
                delta, done = _rnd(qty - wl), 0.0
                for pq, ptk, _ppx in fact_pos.get(k, []):
                    if delta - done <= EPS:
                        break
                    part = _rnd(min(pq, delta - done))
                    try:
                        ex.close_position(type("P", (object,), dict(
                            symbol=pair, direction=d, entry_price=0.0,
                            quantity=part, ticket=ptk, id=""))())
                    except Exception as e:  # один битый тикет не должен ронять весь sync
                        print(f"[mt5] EXIT ERR {pair} {d} {part:.2f} ticket={ptk}: {e}", flush=True)
                        continue
                    done = _rnd(done + part)
                if done > EPS:
                    actions.append(f"EXIT {pair} {d} {done:.2f}")
                    log and print(f"[mt5] EXIT {pair} {d} {done:.2f}", flush=True)
                else:
                    print(f"[mt5] EXIT не исполнен {pair} {d} (нет тикетов/отказ)", flush=True)
            if k in want and qty >= wl - EPS:
                self._sent.pop(k, None)  # факт удовлетворил желание — снимаем флаг
        # _sent по паре/стороне, которой больше нет ни в желании, ни у брокера: иначе
        # следующая сделка с лотом ≤ прошлого молча пропускается → фантом → diff → HALT (cp.025)
        for k in list(self._sent):
            if k not in want and fact.get(k, (0.0,))[0] <= EPS:
                self._sent.pop(k, None); self._sent_ts.pop(k, None)
        # 2) открыть желаемое, которого нет в факте (или недолот), с дедупом лага
        for k, lot in want.items():
            pair, d = k
            # eid для ENTER: первый вход, которого ещё нет у брокера. Иначе два входа
            # по одной цене дают один ref → мост отвечает «Already in position», а модель
            # держит фантом (cp.022: diff +52 → ложный HALT).
            eid = next((e for e in want_eids.get(k, []) if e not in fact_refs), want_eid.get(k, ""))
            have = fact.get(k, (0.0, None))[0]
            miss = _rnd(lot - have)
            _db = int(os.environ.get("FOREX_ENTER_DEBOUNCE", "1"))  # 1 = как в bt (вход на закрытии бара), 2 = старый анти-флап
            if miss > EPS and self._wc.get(k, 0) >= _db:
                sent = self._sent.get(k, 0.0)
                if sent >= miss - EPS:
                    continue  # уже отправлен, ждём исполнения моста
                sig = Signal(symbol=pair, direction=d, price=0.0, timestamp="",
                             strategy=eid, score=1.0)
                ex.open_position(sig, miss)
                self._sent[k] = sent + miss
                self._sent_ts[k] = time.time()
                actions.append(f"ENTER {pair} {d} {eid} {miss:.2f}")
                log and print(f"[mt5] ENTER {pair} {d} {eid} {miss:.2f}", flush=True)
        # 3) drift: цена фила брокера vs модельный вход (знак: + = фил хуже для стороны)
        self._drift = getattr(self, "_drift", set())
        self._drift_rep = getattr(self, "_drift_rep", {})
        for k, lot in want.items():
            f = fact.get(k)
            if not f or f[0] <= EPS or f[2] <= 0 or k in self._drift_rep:
                continue
            pair, d = k
            eid = want_eid.get(k, "")
            en = next((x[4] for x in self.desired
                       if (x[1], "SHORT" if x[2] else "LONG") == k), None)
            if en is None:
                continue
            pip = 0.01 if pair.endswith("jpy") else 0.0001
            dr = (f[2] - en) / pip if d == "LONG" else (en - f[2]) / pip
            self._drift_rep[k] = dr
            self._drift.add(k)
            log and print(f"[drift] {pair} {d} {eid} model={en:.5f} fill={f[2]:.5f} drift={dr:+.1f}p", flush=True)
        # 4) pending-лимитки: ставим на уровне отката, снимаем исполненные/истёкшие
        try:
            from datetime import datetime as _dt, timezone as _tz
            _now = time.time()
            want_lim = {}
            for pair, te, lvl, stop, sess_end, short in self.pending:
                d = "SHORT" if short else "LONG"
                k = (pair, d)
                if fact.get(k, (0.0,))[0] > EPS:
                    continue                      # позиция уже открыта (касание состоялось)
                if _now > sess_end:
                    continue                      # сессия кончилась — лимитка не нужна
                want_lim[_eid("fibo", pair, short, lvl, te)] = (pair, d, lvl, stop, sess_end)
            for _e, (pair, d, lvl, stop, sess_end) in want_lim.items():
                if _e in self._sent_lim or _e in self._lim_done:
                    continue
                sd = abs(stop - lvl) / lvl if lvl else 0.0
                if sd <= 0:
                    continue
                # MINSD как в модели: лимитка не ставится, если стоп < MINSD спредов
                # (иначе live входит в сделку, которую канон отсеял, и движок тут же её EXIT-ит)
                _sp = SPECS.get(pair, (100000,))[3] * SPECS.get(pair, (100000,))[1]
                if self.MINSD > 0 and abs(stop - lvl) < self.MINSD * _sp * max(self.SPREAD, 1.0):
                    continue
                nom = self.eq * self.RF / sd
                _c = SPECS.get(pair, (100000,))[0]
                if self.MAXLEV > 0:
                    _used = sum(_l * SPECS.get(_p, (100000,))[0] * (_px or 1.0)
                                for (_p, _d), (_l, _tk, _px, _o) in fact.items())
                    _room = self.MAXLEV * self.eq - _used
                    if _room <= 0:
                        continue
                    nom = min(nom, _room / max(1, len(want_lim)))
                lot = _rnd(nom / 100000.0 if _c == 100000 else nom / (max(lvl, 1e-9) * _c))
                if lot < STEP:
                    continue
                sig = Signal(symbol=pair, direction=d, price=lvl, timestamp=_dt.now(_tz.utc),
                             strategy=_e, score=1.0)
                if ex.place_limit(sig, lot, expires_at=_dt.fromtimestamp(sess_end, tz=_tz.utc)):
                    self._sent_lim[_e] = (_now, pair)
                    actions.append(f"LIMIT {pair} {d} {lvl:.5f} {_e}")
                    log and print(f"[mt5] LIMIT {pair} {d} @ {lvl:.5f} lot={lot} ref={_e}", flush=True)
            for _e, (_ts, pair) in list(self._sent_lim.items()):
                if _e not in want_lim:
                    ex.cancel_limit(pair, _e)
                    self._sent_lim.pop(_e, None)
                    self._lim_done.add(_e)
                    actions.append(f"CANCEL {pair} {_e}")
                    log and print(f"[mt5] CANCEL limit {pair} ref={_e}", flush=True)
        except Exception as e:
            print(f"[mt5] pending error: {e}", flush=True)
        return actions

    # ---------- главный вход: новый закрытый бар ----------
    def load_history(self, load_fn, pairs, start: str):
        """Посев: загрузить историю для всех пар, один _run_mtm.

        При cold start (start_ts задан) грузим только rolling-окно (roll_days) —
        детекторы каузальны (прогрев ATR14 + окна 480), история старше не нужна,
        а пересборка в ~14x дешевле и память стабильна (папер-модель). При
        FOREX_FULL_REPLAY (start_ts None) — от эпохи (паритет-тест, вся история).
        Накладные бары из data_provider уже содержат 'ts' как datetime.minute."""
        if self.start_ts is not None and self.roll_days:
            # cold start: окно [now - roll_days, now] (как каузальный seed-папер)
            from datetime import datetime, timedelta, timezone
            d0 = (datetime.now(timezone.utc) - timedelta(days=self.roll_days)).strftime("%Y-%m-%d")
            start = d0
        for p in pairs:
            bars = load_fn(p, start)
            if bars:
                self.bars[p] = [dict(b) for b in bars]
        self.recompute()

    def load_batch(self, bars_by_pair: dict):
        """Пакетная загрузка всех баров (для паритет-теста; одна пересборка вместо по-барового O(n²))."""
        for p, bl in bars_by_pair.items():
            self.bars[p] = [dict(b) for b in bl]

    def on_bar(self, pair: str, bar: dict):
        bar = dict(bar)
        # храним ts как есть (datetime, как research); конвертируем в int в _run_mtm
        self.bars.setdefault(pair, []).append(bar)

    def _trim(self):
        """Обрезать self.bars до rolling-окна (roll_days) — история старше не нужна
        для каузальных детекторов (ATR14/L<=5 + окна 480 бар), стабилизирует память
        и скорость пересборки. Возвращает число отброшенных баров."""
        if not self.roll_days:
            return 0
        import datetime as _dt
        cut = int(_dt.datetime.now(_dt.timezone.utc).timestamp()) - self.roll_days * 86400
        dropped = 0
        for p in list(self.bars):
            bl = self.bars[p]
            if not bl:
                continue
            keep = [b for b in bl if _ts_of(b) >= cut]
            dropped += len(bl) - len(keep)
            if keep and keep[-1] is not bl[-1]:
                keep.append(bl[-1])  # всегда держим последний бар
            if keep:
                self.bars[p] = keep
            else:
                self.bars.pop(p, None)
        return dropped

    def _pending_trades(self):
        """Лимитки на уровне отката (канон: вход по lvl).

        Уровень ФИКСИРУЕТСЯ при первом появлении события и живёт до конца сессии —
        ровно как в бэктесте (`fibretr_mtm_amp`: касание ищется до `sess_end`).
        Пересчёт уровня на каждом poll (hh/ll импульса растут) давал дрейф lvl → eid
        менялся → ордер отменялся через 1–2 бара, вход не случался
        (2026-12-14: 11 CANCEL, 0 исполнений).
        Возвращает (pair, te, lvl, stop, sess_end, short).
        """
        import fibretr_mtm_amp as FB
        now = time.time()
        fixed = getattr(self, "_lim_fixed", {})
        for k, (_p, _te, _l, _s, end, _sh) in list(fixed.items()):
            if now > end:
                fixed.pop(k, None)
        for p in self.pairs:
            bars = self.bars.get(p)
            if not bars or len(bars) < 50:
                continue
            try:
                b15 = FB.resample(bars)
                for pair, te, lvl, stop, sess_end, short in FB.pending_events(p, b15):
                    k = _eid("fibo", pair, short, lvl, te)
                    if k not in fixed and now <= sess_end:
                        fixed[k] = (pair, te, lvl, stop, sess_end, short)
            except Exception as e:
                if os.environ.get("FOREX_DEBUG_SYNC"):
                    print(f"[pending] {p}: {e}", flush=True)
        self._lim_fixed = fixed
        return list(fixed.values())

    def recompute(self):
        """Один полный пересчёт (фибо+грид+MTM) — дешёвый на rolling-окне.
        Вызывается ОДИН раз за poll, а не на каждый бар (папер-модель)."""
        trades = self._fibo_trades() + self._grid_trades()
        self._refresh_fills()
        self._run_mtm(trades)
        self.pending = self._pending_trades()
        self.recompute_count += 1
        return self._trim()

    def equity(self) -> float:
        """Источник правды в live — счёт брокера; до первого опроса — модельный eq_full."""
        return self.eq_broker if self.eq_broker is not None else self.eq_full

    def summary(self):
        c = self.cnt
        eb = "n/a" if self.eq_broker is None else f"{self.eq_broker:.2f}"
        dr = "" if self.eq_broker is None else f" diff={self.eq_full - self.eq_broker:+.2f}"
        return (f"filled={c['fill']} gate_skip={c['skip']} stops={c['stops']} "
                f"exits={c['exits']} eq={self.eq:.2f} eq_broker={eb}{dr} "
                f"open_mtm_fibo={self.mtm['fibo']:.2f} open_mtm_grid={self.mtm['grid']:.2f} "
                f"eq_model={self.eq_model:.2f}")


if __name__ == "__main__":
    cfg = load_cfg(pg=None)
    print("dry-run конфиг:", {k: v for k, v in cfg.items() if k != "pairs"})
