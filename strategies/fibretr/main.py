"""fibretr-live main — poll-цикл: опрос новых M1-баров, вызов движка.

Параметры и пары читаются из PostgreSQL shared.strategies (name='fibretr',
version='live', колонка 'yaml'). Исполнение через ExchangeMT5 (по умолчанию
dry-run, пока не задан FOREX_EXEC=1). Не хардкодить ничего.

Запуск:  PYTHONPATH=. python3 strategies/fibretr/main.py
"""

from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

# 🚨 канон cp.024: вход только по лимитке (both = look-ahead). Дефолт ставим ДО импорта
# движка: FB_ENTRY — константа модуля fibretr_mtm_amp, читается на импорте.
os.environ.setdefault("FB_ENTRY", "limit")
os.environ.setdefault("FB_TF", "15min")

from strategies.fibretr.run_fibretr_live import LiveEngine, load_cfg, _ts_of  # noqa: E402


def env_pg() -> dict:
    return {k: os.environ.get(v) for k, v in {
        "host": "FOREX_PG_HOST", "port": "FOREX_PG_PORT", "dbname": "FOREX_PG_NAME",
        "user": "FOREX_PG_USER", "password": "FOREX_PG_PASS"}.items()}


def _guard(eng, ex, cfg, path) -> bool:
    """Стоп-кран: дневной убыток от eq на открытие дня и расхождение модель/брокер.
    Сработал -> desired=[] (sync всё закрывает) и новые входы не берутся до следующего UTC-дня.
    Пороги из PG-конфига: daily_stop_pct (0=выкл), diff_halt_usd (0=выкл)."""
    eng.dd_mult = 1.0
    pct = float(cfg.get("daily_stop_pct") or 0)
    dthr = float(cfg.get("diff_halt_usd") or 0)
    if not ex or (pct <= 0 and dthr <= 0 and float(cfg.get("dd_prot") or 0) <= 0):
        return False
    eq = ex.get_account_balance()
    if not eq:
        return False
    day = datetime.now(timezone.utc).date().isoformat()
    st = {}
    if os.path.exists(path):
        try:
            st = json.loads(open(path).read())
        except Exception:
            st = {}
    if st.get("day") != day:
        st = {"day": day, "open": eq, "halted": False, "reason": "", "diff0": st.get("diff0"),
              "peak": st.get("peak")}   # пик eq живёт сквозь дни — база для тормоза DD
    # diff0 — расхождение на момент привязки (eq_offset по определению даёт diff при cold start):
    # ловим УХОД diff от базы, а не саму базу.
    # eq_broker = equity брокера (баланс + плавающий), поэтому сравниваем с eq_full
    # (реализованный + модельный MTM), а не с eq_model (только реализованный) — иначе
    # diff = плавающий PnL брокера и diff_halt срабатывает на ровном месте.
    _d = None
    if eng.eq_full:
        _d = eng.eq_full - eq
        if st.get("diff0") is None:
            st["diff0"] = _d
    if not st.get("halted") and pct > 0 and eq <= st["open"] * (1 - pct):
        st.update(halted=True, reason=f"дневной стоп {pct*100:.1f}%: eq {eq:.2f} от open {st['open']:.2f}")
    if not st.get("halted") and dthr > 0 and _d is not None and abs(_d - st["diff0"]) > dthr:
        st.update(halted=True, reason=f"diff модель/брокер ушёл на {_d-st['diff0']:+.2f} > {dthr}")
    # тормоз компаунда: DD от пика eq -> множитель риска (1 -> dd_floor)
    peak = max(float(st.get("peak") or eq), eq); st["peak"] = peak
    prot = float(cfg.get("dd_prot") or 0); dmax = float(cfg.get("dd_max") or 0)
    floor = float(cfg.get("dd_floor") or 0)
    mult = 1.0
    if prot > 0 and peak > 0:
        dd = 1.0 - eq / peak
        if dd > prot:
            mult = max(floor, 1.0 - (dd - prot) / max((dmax if dmax > prot else 2 * prot) - prot, 1e-9))
            print(f"[guard] DD {dd*100:.1f}% от пика {peak:.2f} -> риск x{mult:.2f}", flush=True)
    eng.dd_mult = mult
    if st.get("halted") and eng.desired:
        print(f"[guard] HALT {st['reason']} — закрываю всё, входов не будет до {day}+1", flush=True)
        eng.desired = []
    try:
        open(path, "w").write(json.dumps(st))
    except Exception:
        pass
    return bool(st.get("halted"))


def main():
    pg = {k: v for k, v in env_pg().items()}
    # реальная схема баров M1 для FX-пар — найти и использовать (см. тренд-sma data_provider)
    from strategies.trend_sma.data_provider import load_ticker_bars as load_bars
    cfg = load_cfg(pg=pg or None)
    pairs = [p.strip() for p in str(cfg.get("pairs", "")).split(",") if p.strip()]

    ex = None
    if os.environ.get("FOREX_EXEC") == "1":
        from tqa_f.connector.exchange_mt5 import ExchangeMT5
        ex = ExchangeMT5()
    eng = LiveEngine(cfg, ex=ex)
    epoch = os.environ.get("FOREX_EPOCH", None) or _default_epoch()
    # COLD START: счёт сброшен на START (2400) — движок исполняет только сделки,
    # открытые ПОСЛЕ момента запуска, и компаундит eq от реального баланса, а не от
    # реплеенного за год гипотетического капитала. Паритет по входам (сигналам) сохранён,
    # лоты — от фактического eq=START. start_ts=None -> реплей истории (паритет-тест).
    # Устанавливается ДО load_history, иначе seed уже отреплеит год в eq.
    if not os.environ.get("FOREX_FULL_REPLAY"):
        # start_ts = момент первого запуска (не догон), персистится в .live_state:
        # рестарт продолжает с той же точки, иначе cold-start рвёт модель (cp.014).
        _state = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".live_state")
        _st = os.environ.get("FOREX_START_TS")
        if not _st and os.path.exists(_state):
            _st = open(_state).read().strip() or None
        if not _st:
            _st = str(int(datetime.now(timezone.utc).timestamp()))
            open(_state, "w").write(_st)
        eng.start_ts = int(_st)
        # анти-догон: исполняем только сигналы новее запуска процесса. Модель/MTM остаются
        # от start_ts (рестарт не рвёт eq), но старые входы не открываем по текущей цене (cp.024).
        # Пустой счёт у брокера = сохранять в модели нечего: любая «открытая» сделка в ней
        # фантом (её нет у брокера) → diff растёт до diff_halt_usd и guard флэтит счёт.
        # Поэтому старт модели = старт процесса, независимо от возраста start_ts.
        if ex is not None and not ex.get_positions():
            eng.start_ts = int(time.time())
            open(_state, "w").write(str(eng.start_ts))
            print(f"[cold-start] счёт пуст → модель с нуля ({eng.start_ts})", flush=True)
        eng.exec_start_ts = eng.start_ts
    # якорь ДО посева: иначе первый _run_mtm в load_history посчитает eq без offset
    # (и стартовый sync покажет +40, а следующий poll — 0)
    if not os.environ.get("FOREX_FULL_REPLAY") and ex is not None:
        # offset = факт − реплей: eq_model = баланс брокера + PnL после старта (без дрейфа)
        _off = os.environ.get("FOREX_EQ_OFFSET")
        eng.eq_offset = float(_off) if _off else (ex.get_balance() - eng.START)
        # баланс ДО посева: иначе seed-recompute отдаёт реплей-eq (фантом), и первый
        # sync/guard работают не от факта (cp.021)
        eng.eq_broker = ex.get_balance() or None
        eng.eq_bal = eng.eq_broker
        print(f"[cold-start] start_ts={eng.start_ts} eq_offset={eng.eq_offset:+.2f} (eq = баланс брокера + PnL после старта)", flush=True)
    # посев: один раз загружаем историю от эпохи старта (каузальный старт движка)
    eng.load_history(load_bars, pairs, epoch)
    print(f"fibretr-live: pairs={len(pairs)} bars_total={sum(map(len, eng.bars.values()))} "
          f"epoch={epoch} START={cfg['START']} REINV={cfg['REINV']} CAP={cfg['CAP']} "
          f"SLIP={cfg['SLIP']} LEV={cfg['LEV']} MAXLEV={cfg.get('MAXLEV',0)} "
          f"SPREAD={eng.SPREAD} SWAP={eng.SWAP} MINSD={eng.MINSD} XHOLD={eng.XHOLD} "
          f"RF={eng.RF} RG={eng.RG} X={__import__('fibretr_mtm_amp').X} trail={cfg.get('trail_k')}/{cfg.get('trail_act')} "
          f"exec={'LIVE' if ex else 'dry-run'}", flush=True)

    seen: dict[str, int] = {}
    # после load_history движок уже владеет всей историей — метим последний бар каждой пары,
    # чтобы poll догружал ТОЛЬКО новые M1-бары, а не ре-инжектил всю историю заново.
    for p, bars in eng.bars.items():
        if bars:
            b = bars[-1]
            ts_last = _ts_of(b)  # naive = UTC; .timestamp() на naive берёт TZ хоста (−8ч здесь)
            seen[p] = ts_last
    print(f"[poll-seed] seen метим последний бар каждой из {len(seen)} пар", flush=True)
    # стартовый sync: вычистить рассинхрон с фактом сразу (даже если новых баров нет)
    _halt = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".halt_state")
    if ex:
        try:
            _guard(eng, ex, cfg, _halt)
            eng.sync(ex)
            eng.eq_broker = ex.get_account_balance() or None  # equity брокера = источник правды
            eng.eq_bal = ex.get_balance() or eng.eq_bal
            print(f"[mt5] стартовый sync выполнен {eng.summary()}", flush=True)
            # база diff фиксируется ЗАНОВО после sync: до него eq_full ещё реплейный,
            # и diff0 уезжает (напр. −30.55) → guard срабатывает на +20 вместо +50 (cp.025)
            try:
                _hs = json.loads(open(_halt).read())
                if not _hs.get("halted"):
                    _hs["diff0"] = None
                    open(_halt, "w").write(json.dumps(_hs))
            except Exception:
                pass
        except Exception as e:
            print(f"[mt5] стартовый sync fail: {e}", flush=True)
    while True:
        pending: dict[str, list] = {}  # новые бары по паре
        for p in pairs:
            try:
                # инкрементальный опрос: грузим ТОЛЬКО новые бары (после последнего seen),
                # НЕ всю историю от эпохи — экономит CH и CPU. last_ts хранит int-время.
                last_ts = seen.get(p)
                if last_ts is not None:
                    start = datetime.fromtimestamp(last_ts, tz=timezone.utc).strftime("%Y-%m-%d")
                else:
                    start = epoch
                bars = load_bars(p, start)  # с CH-кэшем дёшево для узкого окна
            except Exception as e:
                print(f"[{p}] load fail: {e}", flush=True)
                continue
            if not bars:
                continue
            fresh = []
            last_seen = seen.get(p)
            for b in bars:
                ts_last = _ts_of(b)  # без .timestamp(): на naive он зависит от TZ хоста (cp.025)
                # строго новые бары: ts ОБЯЗАТЕЛЬНО больше последнего уже обработанного.
                # НЕ '!= seen', иначе все старые бары дня (ts != макс) попадут как 'fresh'
                # и будут добавлены дубликатами -> eng.bars растёт квадратично, вечный CPU.
                if last_seen is None or ts_last > last_seen:
                    last_seen = ts_last
                    fresh.append(b)
                    seen[p] = ts_last
            if fresh:
                pending[p] = fresh
        if pending:
            # папер-модель: накопить ВСЕ новые бары, ОДНА пересборка за poll
            # (не побарово — иначе каждый M1-бар = полный пересчёт 13 пар за окно).
            n_bars = 0
            for p, fresh in pending.items():
                for b in fresh:
                    eng.on_bar(p, b)
                    n_bars += 1
            dropped = eng.recompute()
            if ex:
                try:
                    eng.eq_broker = ex.get_account_balance() or None  # equity брокера (для diff/guard)
                    eng.eq_bal = ex.get_balance() or None             # баланс = якорь модели (без плавающего)
                except Exception as e:
                    print(f"[recon] broker equity fail: {e}", flush=True)
            print(f"[poll] +{n_bars} бар (drop={dropped}) bars_total={sum(map(len, eng.bars.values()))} {eng.summary()}", flush=True)
        # guard+sync КАЖДЫЙ цикл, не только на новом баре: иначе рассинхрон с брокером
        # (позиция, закрытая в модели) живёт до следующего бара — на H6 это часы.
        if ex:
            try:
                eng.eq_broker = ex.get_account_balance() or eng.eq_broker
                eng.eq_bal = ex.get_balance() or eng.eq_bal
            except Exception as e:
                print(f"[recon] broker equity fail: {e}", flush=True)
            try:
                _guard(eng, ex, cfg, _halt)
                eng.sync(ex)
            except Exception as e:
                print(f"[mt5] sync fail: {e}", flush=True)
        eng.dump_status()
        if os.environ.get("FOREX_ONESHOT") == "1":
            break
        time.sleep(int(os.environ.get("FOREX_POLL", "60")))


def _default_epoch() -> str:
    # эпоха по умолчанию: начало текущего года (паритет с research-бэктестом за год);
    # переопределяется FOREX_EPOCH=YYYY-MM-DD.
    y = datetime.now(timezone.utc).year
    return f"{y}-01-01"


if __name__ == "__main__":
    main()
