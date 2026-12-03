"""fibretr-live main — poll-цикл: опрос новых M1-баров, вызов движка.

Параметры и пары читаются из PostgreSQL shared.strategies (name='fibretr',
version='live', колонка 'yaml'). Исполнение через ExchangeMT5 (по умолчанию
dry-run, пока не задан FOREX_EXEC=1). Не хардкодить ничего.

Запуск:  PYTHONPATH=. python3 strategies/fibretr/main.py
"""

from __future__ import annotations

import os
import sys
import time
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from strategies.fibretr.run_fibretr_live import LiveEngine, load_cfg  # noqa: E402


def env_pg() -> dict:
    return {k: os.environ.get(v) for k, v in {
        "host": "FOREX_PG_HOST", "port": "FOREX_PG_PORT", "dbname": "FOREX_PG_NAME",
        "user": "FOREX_PG_USER", "password": "FOREX_PG_PASS"}.items()}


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
    # якорь ДО посева: иначе первый _run_mtm в load_history посчитает eq без offset
    # (и стартовый sync покажет +40, а следующий poll — 0)
    if not os.environ.get("FOREX_FULL_REPLAY") and ex is not None:
        # offset = факт − реплей: eq_model = баланс брокера + PnL после старта (без дрейфа)
        _off = os.environ.get("FOREX_EQ_OFFSET")
        eng.eq_offset = float(_off) if _off else (ex.get_balance() - eng.START)
        print(f"[cold-start] start_ts={eng.start_ts} eq_offset={eng.eq_offset:+.2f} (eq = баланс брокера + PnL после старта)", flush=True)
    # посев: один раз загружаем историю от эпохи старта (каузальный старт движка)
    eng.load_history(load_bars, pairs, epoch)
    print(f"fibretr-live: pairs={len(pairs)} bars_total={sum(map(len, eng.bars.values()))} "
          f"epoch={epoch} START={cfg['START']} REINV={cfg['REINV']} CAP={cfg['CAP']} "
          f"SLIP={cfg['SLIP']} exec={'LIVE' if ex else 'dry-run'}", flush=True)

    seen: dict[str, int] = {}
    # после load_history движок уже владеет всей историей — метим последний бар каждой пары,
    # чтобы poll догружал ТОЛЬКО новые M1-бары, а не ре-инжектил всю историю заново.
    for p, bars in eng.bars.items():
        if bars:
            b = bars[-1]
            ts_last = int(b["ts"].timestamp()) if hasattr(b["ts"], "timestamp") else int(b["ts"])
            seen[p] = ts_last
    print(f"[poll-seed] seen метим последний бар каждой из {len(seen)} пар", flush=True)
    # стартовый sync: вычистить рассинхрон с фактом сразу (даже если новых баров нет)
    if ex:
        try:
            eng.sync(ex)
            eng.eq_broker = ex.get_account_balance() or None  # equity брокера = источник правды
            print(f"[mt5] стартовый sync выполнен {eng.summary()}", flush=True)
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
                ts_last = int(b["ts"].timestamp()) if hasattr(b["ts"], "timestamp") else int(b["ts"])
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
                    eng.eq_broker = ex.get_account_balance() or None  # equity брокера, не модельный реплей
                except Exception as e:
                    print(f"[recon] broker equity fail: {e}", flush=True)
            print(f"[poll] +{n_bars} бар (drop={dropped}) bars_total={sum(map(len, eng.bars.values()))} {eng.summary()}", flush=True)
            if ex:
                try:
                    eng.sync(ex)
                except Exception as e:
                    print(f"[mt5] sync fail: {e}", flush=True)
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
