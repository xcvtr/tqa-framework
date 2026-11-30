# Checkpoint — live fibretr-папер (2026-11-30, ~15:05 UTC)

## СОСТОЯНИЕ (факт на диск, переживает trim)
- **live-папер на демо MT5 AlfaForex РАБОТАЕТ**: PID **652799**, процесс-хендл `proc_c7d8871fff0e`
  (nohup `python3 -u main.py > live.log 2>&1`, FOREX_EXEC=1 FOREX_ROLL_DAYS=30).
- Старт ~12:25 UTC. Poll ~#6. CPU 2-4% (норма), счёт чист **$2400**, позиций 0.
- Heartbeat-уведомления каждые 2 мин — **штатно** (poll-сон), НЕ перезапускать, НЕ чинить.
- Мост `mt5_bridge.py --loop` (PID 3254480) жив.

## ФАКТЫ О ДАННЫХ
- CH бары forex.bars пишутся **ВОЛНАМИ** (лоадер `mt5_roll_live.py --cycle 90`, Wine, PIDs 1836691/1837550): паузы 10-20 мин, потом разом +120..+260 баров. Движок снимает пакетно — это норма, не баг.
- max bar стоял: 13:20→13:40→14:00→14:20→14:40. Лоадер НЕ трогать (чужой конвейер, пользователь не давал добро).

## ЧТО СДЕЛАНО В ЭТОЙ СЕССИИ (закрыто)
1. Устранён live-шторм CPU 94%→2-4%: `on_bar` append + одна `recompute()` за poll (`on_batch`), убран `importlib.reload(SW)`, rolling 30д (`FOREX_ROLL_DAYS=30`).
2. `test_parity_eq.py` EXIT=0 — паритет бит-в-бит сохранён.
3. AGENTS.md в /home/user/projects/tqa-f переписан с MOEX/TQA-M на **FX (fibretr+grid AlfaForex)**.
4. Урок записан в скилл `fibretr-tqa-f`.

## СЛЕДУЮЩИЙ ШАГ
- Наблюдать: появится poll с filled>0 → позиция открыта → отчитаться.
- Процесс упал → увидим уведомление об exit → рестарт (команда в AGENTS.md).
- Сборщик M1 по-прежнему волновой — вопрос к пользователю, не исправлять молча.

## КОМАНДА РЕСТАРТА (если упал)
cd /home/user/projects/tqa-f/strategies/fibretr
export PYTHONPATH=.:../..:../../research/h6-fibretr
export FOREX_EXEC=1 FOREX_ROLL_DAYS=30
nohup python3 -u main.py > live.log 2>&1 &