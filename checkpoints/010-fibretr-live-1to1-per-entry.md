---
title: "fibretr live: исполнение 1:1 по входам + честный equity"
checkpoint: 010
date: 2026-12-01
tags: [checkpoint, tqa-f, fibretr, live, mt5, bridge]
---

# 010 — fibretr live: 1:1 по входам + честный equity

Дата: 2026-12-01 (UTC). Проект: `tqa-f` (live-движок) + `TQA-FX-TOP` (Wine-мост).

## Проблема (что было сломано)

1. **Схлопывание входов.** `sync` агрегировал желаемое по `(пара, сторона)` и слал один
   суммарный ордер. У брокера одна позиция = одна средняя цена входа, один margin, один
   тикет → раздельных стопов/выходов у 3 входов usdjpy не существовало.
2. **EXIT убивал всю позицию.** `mt5_bridge.close_position` закрывал ВСЕ позиции символа,
   объём игнорировал → при частичном выходе остаток переоткрывался по рынку (лишний спред,
   сброс цены входа). Инцидент: audjpy закрыт по 106.055, переоткрыт по 106.179.
3. **Спам сигналов.** Сырые лоты (0.0222) vs факт (0.02) → 12 мусорных строк
   `ENTER 0.002` / `EXIT 0.00` в час.
4. **Мост падал.** `AttributeError: 'NoneType' object has no attribute 'ask'` при `tick=None`
   → цикл `--loop` умирал, EXIT висели необработанными.
5. **Ложный equity.** Движок показывал 2418.16 при балансе брокера 2381.35: `FOREX_START_TS`
   заставлял догонять сделки, которых на счёте не было.

## Что сделано

┌─────────────────────────┬──────────────────────────────────────────────────────────────┐
│ Слой                    │ Изменение                                                    │
├─────────────────────────┼──────────────────────────────────────────────────────────────┤
│ run_fibretr_live.sync   │ ключ `(пара, сторона, id входа)` вместо `(пара, сторона)`    │
│                         │ id = md5(strat|pair|side|entry_price)[:12] — детерминирован  │
│                         │ → стабилен между рестартами                                  │
│ run_fibretr_live.eq     │ `eq_offset = баланс брокера − START`; eq = START + offset +  │
│                         │ PnL после start_ts; догон `FOREX_START_TS` больше не         │
│                         │ подмешивает несуществующие сделки                            │
│ exchange_mt5            │ ENTER пишет `ref` (=id входа) в `fx_top.mt5_signals`;          │
│                         │ `get_positions` читает `ticket` и `comment` (TQA-<id> → id)   │
│ exchange_mt5            │ EXIT пишет `ticket` + `lot_size` (частичное закрытие)         │
│ mt5_bridge.close_pos    │ параметр `volume` (None = вся позиция), min с объёмом позиции │
│ mt5_bridge EXIT         │ при наличии `ticket` → `mt5.positions_get(ticket=…)`, закрытие │
│                         │ ТОЛЬКО этой позиции; иначе старое поведение (по символу)      │
│ mt5_bridge ENTER        │ дедуп по `ref` (comment), а не «уже есть позиция направления»; │
│                         │ противоположную позицию НЕ трогает (её закрывает EXIT)        │
│ mt5_bridge              │ `MAX_POSITIONS` 10→40 (env), no-tick guard в маржинальном кэпе │
│ mt5_bridge schema       │ `mt5_signals.ticket BIGINT`, `mt5_signals.ref TEXT` (ALTER IF  │
│                         │ NOT EXISTS); `mt5_account.positions[].comment`                │
└─────────────────────────┴──────────────────────────────────────────────────────────────┘

## Проверки (факт, не предположение)

- 2 позиции USDJPY на счёте с разными comment `TQA-aaa111` / `TQA-bbb222` — пирамида больше
  не схлопывается.
- Частичное закрытие по тикету: позиция 0.02 → EXIT 0.01 → осталось 0.01, вторая позиция
  того же символа не тронута.
- Проба sync на mock-брокере (`tmp/probe_sync11b.py`):
  1) пустой счёт, 3 входа usdjpy + audusd + audjpy → 5 отдельных ордеров, eid уникальны;
  2) факт == желаемое → 0 действий (идемпотентность);
  3) выпал один вход → ENTER только его eid;
  4) лишняя позиция → EXIT по её тикету.
- Live: `eq_offset=-23.65`, лог `[poll] … eq=2376.35` == баланс брокера 2376.35.

## Состояние на момент чекпойнта

┌──────────────────────┬───────────────────────────┐
│ Параметр             │ Значение                  │
├──────────────────────┼───────────────────────────┤
│ Баланс / equity      │ 2376.35 / 2376.35 USD     │
│ Позиции              │ 0                         │
│ Пар в конфиге        │ 13 (DEFAULT_CFG из PG)    │
│ START / REINV / CAP  │ 2400 / 1.0 / 20           │
│ Сервис               │ tqa-f-fibretr active      │
│ Мост                 │ mt5_bridge.py --loop жив  │
│ Бары в движке        │ 388 839 M1                │
└──────────────────────┴───────────────────────────┘

## Известное расхождение (НЕ исправлено)

Бары в CH отстают на ~20 мин: лоадер `update_forex_bars.sh` в crontab `*/20`, вставка
пакетом. Вход исполняется по цене на момент доставки бара, а не по цене закрытия бара →
цена входа live ≠ bt. Лечение: перевести лоадер на `*/1` (решение за пользователем).

## Файлы

- `strategies/fibretr/run_fibretr_live.py` — `_eid()`, `eq_offset`, `sync()` 1:1
- `strategies/fibretr/main.py` — eq_offset на cold start
- `tqa_f/connector/exchange_mt5.py` — ref/ticket в сигналах, comment→id в позициях
- `tqa_f/connector/exchange_base.py` — `Position.ticket`
- `/home/user/projects/TQA-FX-TOP/engine/mt5_bridge.py` — EXIT по тикету, частичный объём,
  ref в comment, comment в payload, MAX_POSITIONS=40, no-tick guard
- Коммиты: `452b69d`, `147ff7b` (tqa-f), `1e9c6be` (TQA-FX-TOP)

## Как продолжить

```bash
systemctl --user status tqa-f-fibretr
psql -h 10.0.0.64 -U postgres -d forex -c \
  "SELECT type,action,symbol,lot_size,ticket,ref,processed_at IS NOT NULL done
   FROM fx_top.mt5_signals WHERE created_at > now()-interval '30 min' ORDER BY created_at"
tail -5 /home/user/projects/tqa-f/strategies/fibretr/live.log
```

Признак поломки 1:1: в `mt5_account.positions` два ордера одного символа с ОДИНАКОВЫМ
comment (значит мост не пишет ref) либо EXIT без `ticket` (закроет все позиции символа).
