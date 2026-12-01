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
## 2026-12-01 — запуск в торг + 2 бага исполнения
Запуск теперь через systemd --user (переживает смерть сессии Hermes):
  systemctl --user status|restart tqa-f-fibretr   (unit: ~/.config/systemd/user/tqa-f-fibretr.service)
  drop-in epoch.conf: FOREX_START_TS=<epoch> — догон открытых сделок при рестарте.
Причина «0 сделок» (filled=0 всегда): _run_mtm считал epoch бара как naive .timestamp()
→ локальная зона +08, grid уезжал на 8ч назад, ts_entry > grid → входы не филились.
Фикс: _ts_of/_ts нормализуют naive→UTC. Второй баг: лот был nom/1000 → nom/100000 (контракт 100k).
Первый запуск 06:31Z: 3 позиции (AUDUSD 0.02, AUDJPY 0.02, USDJPY 0.19), equity 2400→2396.

## 2026-12-01 (вечер) — 1:1 по входам
- sync: ключ `(пара, сторона, id входа)`; id = md5(strat|pair|side|entry_price)[:12], детерминирован → стабилен между рестартами.
- мост: ENTER пишет `ref` в comment `TQA-<id>`, позиции отдаются с `ticket`+`comment` в `fx_top.mt5_account.positions`; EXIT закрывает КОНКРЕТНЫЙ тикет (`mt5.positions_get(ticket=…)`) с частичным объёмом (`lot_size`).
- ENTER больше не блокируется «Already in position» при другом `ref`; противоположную позицию не трогает (её закрывает EXIT).
- MAX_POSITIONS 10→40 (env), no-tick guard в маржинальном кэпе (мост падал `AttributeError: 'NoneType' has no attribute 'ask'` и умирал циклом).
- eq = баланс брокера + PnL после старта (`eq_offset`), догон `FOREX_START_TS` убран → расхождение 2418 vs 2381 закрыто.
- Проверено: 2 позиции USDJPY с разными comment (TQA-aaa111/TQA-bbb222), частичное закрытие по тикету 0.02→0.01; sync-проба: 3 входа usdjpy = 3 отдельных ордера с уникальными eid, идемпотентен, EXIT по тикету.
- ⚠️ Бары в CH отстают на ~20 мин (лоадер `*/20`), вход исполняется по цене на момент доставки бара, не на закрытии — расхождение с bt по цене входа.
