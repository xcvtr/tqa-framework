---
title: "Хвост: лоадер MT5-AlfaForex — контекст для починки"
date: 2026-11-26
from: hermes (TQA-crypto)
to: коллега tqa-f
tags: [handoff, loader, alfaforex, mt5]
---

# Лоадер MT5-AlfaForex: состояние и что чинить

> Передано из TQA-crypto (сообщение ошибочно пришло туда). Лоадер живёт
> в **TQA-FX-TOP**, но обслуживает CH `forex.bars`, которым пользуется tqa-f.
> Коллега в tqa-f разбирает и чинит.

## Где живёт код

- **Рабочий догонщик:** `TQA-FX-TOP/loaders/bars_catchup_container.py` (105 строк)
  - контейнер `mt5` (`mt5-alfaforex-golden`), wine, терминал `terminal64.exe /portable` ЖИВ
  - запуск по cron хоста **каждые 20 мин**: `docker cp` → `docker exec mt5 winpython C:/Python311/python.exe`
  - читает M1 через `import MetaTrader5 as mt5`, пишет в CH `http://10.0.0.64:8123/?database=forex` → `forex.bars`
- `~/.hermes/scripts/update_forex_bars.sh` — cron-обёртка (на хосте)
- лог: `~/.hermes/logs/update_forex_bars.log`

## Уже хорошее (не ломать)
- Инкрементально: вставляются только минуты строго `> max(time)` в CH (нет дублей)
- Динамический список всех символов терминала (акции `#…`, крипта, металлы, FX)
- Отсев «склеенных» баров: `high<max(o,c) | low>min(o,c) | ход>5%`
- Финальная проверка + `ALARM` при битых барах в CH
- **Конвенция времени (проверена 2026-11-24):** MT5 отдаёт эпохи в МСК-фрейме (UTC+3);
  stored в CH = `datetime.fromtimestamp(ep, utc) - 3h` (истинный UTC).
  `copy_rates_range/from_pos` используют тот же МСК-фрейм.

## Требует починки (боли)
1. **Хрупкость запуска:** скрипт каждый крон подкладывается через `docker cp` —
   при пересоздании контейнера лоадер пропадает (не в образе).
2. **Лаг 20 минут** из-за cron — для M1-сопровождения многовато. Нужен постоянный процесс
   с задержкой ~1 мин (демон/внутри контейнера), а не 20-мин крон.
3. **Много loader'ов, нет единого:** `bars_catchup_container.py`, `backfill_*.py`,
   `fx_bars_loader.py` — стоит свести в один.
4. **`MetaTrader5` модуль на хосте НЕ установлен** — запуск только через wine-python
   внутри контейнера. (Проверено: `python3 -c "import MetaTrader5"` — fail.)

## Диагностика (2026-11-26)
- Контейнер `mt5` Up (терминал жив), python-модуля `MetaTrader5` на хосте нет.
- Исходников Alfa-лоадера в `/home/user/projects` вне TQA-FX-TOP — НЕТ (только внутри образа).
- `forex.bars`: схема symbol(String) + time/ohlc/vol(M1, MСК−3ч=UTC), 140+ символов,
  до 2026-11-26 04:20 UTC, непрерывно доливается.

## Надо решить у коллеги
- Демонизировать (1-мин цикл) ИЛИ зашить в образ + стабильный cron.
- Зафиксировать единый loader. Решить контракт времени однозначно для всех loader'ов
  (сейчас `data_provider` tqa-f: история −2ч до 2026-08-10, live UTC — контракт не совпадает
  с −3ч из catchup! — это РАСХОЖДЕНИЕ, требует сверки).

## Файлы для сверки
- `TQA-FX-TOP/loaders/bars_catchup_container.py`
- `/home/user/projects/tqa-f/AGENTS.md` (спека AlfaForex 2026-11-19, `tqa_f/data/forex_specs.py`)
