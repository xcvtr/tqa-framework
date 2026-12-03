# 014 — live sync: eid-дрейф, дебаунс, якорь eq на баланс брокера

Дата: 2026-12-03

## Симптом
`eq_model` уезжал от брокера на +22…+40; в логе десятки `ADOPT`/`ENTER` на 3 реальные позиции.

## Причины и фиксы (`strategies/fibretr/run_fibretr_live.py`, `main.py`, `tqa_f/connector/exchange_mt5.py`)

1. **Ключ синка включал eid.** `_eid` = md5(strat|pair|dir|entry_price) — при сдвиге rolling-окна
   цена входа меняется, eid «плывёт», позиция перестаёт опознаваться → повторные ENTER.
   → ключ `(pair, dir)`; eid только для отправки сигнала (`want_eid`).
2. **Комментарий EA обрезан** (`TQA-208a8f8a-6d3`, 12 симв.) → ref берём из `signals` по тикету,
   комментарий — фолбэк.
3. **Нет дебаунса.** Граница окна дёргает сделку каждый poll → ENTER/EXIT флап каждые 30 с.
   → ENTER требует 2 poll'а подряд в `want`, EXIT — 2 poll'а вне `want` (`_wc`/`_ac`).
4. **Пропуск «чужих» позиций** (ADOPT) убран — лишний объём закрывается (`EXIT usdcad 0.14`).
5. **Якорь eq ставился ПОСЛЕ `load_history`** → первый `_run_mtm` считал eq без offset:
   стартовый sync +39, следующий poll 0. → `eng.eq_offset = баланс − START` ставится ДО посева.
6. **`start_ts` персистится** в `strategies/fibretr/.live_state` — рестарт не делает cold-start.

## Результат (живой лог, MT5 paper)
- cold-start: `eq_offset=-44.23`, стартовый sync `diff=-2.58` (было +39).
- Устойчиво: `diff` −3.5…−4.4 при `open_mtm_fibo` −1.7…−2.0 (остаток = swap/комиссия + drift входов).
- После рестарта: 0 ENTER/EXIT за 6+ poll'ов, 3 позиции = желаемое.

## Не тронуто
- Сам `eq_offset` не персистится — пересчитывается от `get_balance()` при каждом старте (by design).
