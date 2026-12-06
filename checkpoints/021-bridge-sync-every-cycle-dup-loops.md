# 021 — fibretr: sync моста каждый цикл + 42 дубля bridge-петель

Дата: 2026-12-07 (MSK+5)

## Что найдено

1. **Sync моста жил внутри `if pending:`** (`strategies/fibretr/main.py`) — сверка модель↔брокер выполнялась только при появлении нового бара. Детектор H6 → расхождение могло висеть до 6 часов.
   Симптом: позиция `nzdusd LONG 0.04` (наша, comment `TQA-`), модель уже закрыла (`stops=1`, `open_mtm=0`), брокер держал.
2. **42 копии `run_bridge_loop.sh` в контейнере `mt5`** (Dec 5 05:36 UTC +, каждые 3 мин). Причина — крон-джоб `fa0b2508134e` «TQA-FX MT5 bridge watchdog» (`every 2m`) стартовал новый вечный цикл без проверки уже запущенного. `mt5_bridge.py` не делает атомарного claim (`SELECT ... WHERE processed_at IS NULL` → execute → mark), т.е. N копий = N исполнений одного сигнала.

## Что исправлено

- `strategies/fibretr/main.py`: `_guard()` + `eng.sync(ex)` вынесены из `if pending:` — работают каждый цикл (60 с). Коммит `a830a29`.
- `run_bridge_loop.sh`: `exec 9>/tmp/bridge.loop.lock; flock -n 9 || exit 0` — второй инстанс сразу выходит. Контейнер + репо `TQA-FX-TOP/docker/run_bridge_loop.sh`, коммит `4d56939`.
- 42 петли убиты, запущена одна (`pgrep -c -f run_bridge_loop.sh` = 1).
- Джоб-watchdog `fa0b2508134e` уже paused (с 2026-12-05 15:37) — не включать без flock-фикса (он теперь в скрипте, но джоб запускает свой `mt5_fx_watchdog.sh`).

## Проверка

- `[mt5] EXIT nzdusd LONG 0.04` ушёл сразу после рестарта, без нового бара — фикс работает.
- Брокер отвечает `retcode=10018 Market closed` (вс 22:4x UTC) → сигнал висит `processed_at=NULL` и ретраится каждые ~80 с; закроется при открытии рынка.
- `eq_broker=2400.02` vs модель `2400.00`, diff −0.02 (MTM незакрытой позиции).
- Одна петля: `pgrep -c -f run_bridge_loop.sh` = 1, bridge exit 0 каждый цикл.

## Осталось

- Проверить закрытие nzdusd после открытия рынка (Mon ~00:00–01:00 UTC).
- Атомарный claim сигнала в `mt5_bridge.py` (`UPDATE ... WHERE processed_at IS NULL RETURNING`) — не сделан, защита сейчас только на уровне «один инстанс».
