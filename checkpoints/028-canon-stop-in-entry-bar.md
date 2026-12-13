---
title: "Канон cp.028: стоп проверяется в баре входа (look-ahead устранён)"
checkpoint: 28
date: 2026-12-13
tags: [checkpoint, tqa-f, fibretr, canon, look-ahead]
---

## Что изменилось

Найденный в cp.027 look-ahead устранён: позиция, открытая лимиткой в баре `i`, теперь сразу проверяется на прокол стопа в этом же баре (`low <= st` для long, `high >= st` для short). Раньше стоп начинал проверяться только с `i+1`, т.к. позиция добавлялась в `op` после цикла закрытий.

Правки симметрично:
- `research/h6-fibretr/portfolio_backtest.py` — блок входа (после сайзинга, до `op.append`).
- `strategies/fibretr/run_fibretr_live.py` — `_run_mtm`, тот же порядок.

## Новый канон (13 пар, $100k модель, REINV=1, CAP=20, MAXLEV=15, XHOLD=1440, MINSD=3, SPREAD=1, SWAP=1)

- **2022:** filled=858 stops=493 WR=87.3% ret=**+6813.5%** MaxDD=**−13.65%**
- **2023:** filled=807 stops=488 WR=78.5% ret=**+1432.5%** MaxDD=**−13.65%**
- **2024:** filled=1157 stops=504 WR=82.4% ret=**+5305.9%** MaxDD=**−13.49%**
- **2025:** filled=776 stops=367 WR=81.7% ret=**+7588.6%** MaxDD=**−11.40%**
- **2026 (IS):** filled=862 stops=368 WR=79.3% ret=**+409.1%** MaxDD=**−16.88%** (DDhl −18.60%)

Было (с look-ahead): 2023 +1854.6, 2024 +5714.1, 2025 +8803.4, 2026 +518.5/−9.22.
Дельта 2026: 31 сделка закрывается стопом в баре входа (3.6% от 862).

## Паритет

`test_parity_eq.py` → **PASS**: ENG == REF, `filled=862 gate_skip=759 stops=368 exits=525`, `spnl fibo=409140` (+START=100000).

## Что НЕ менялось

Параметры (PG `shared.strategies` fibretr/live) те же — изменился только код модели. Сервис перезапущен, подхватил новый движок.

## Открыто

1. Дубли CH: ~0.9% минут у eurusd/eurjpy/usdjpy/gbpjpy с разными OHLC → недетерминизм `load_ticker_bars`.
2. Причина падения моста не найдена (wine `ShellExecuteEx failed`, без traceback) — только watchdog.
3. Понедельник: первая реальная лимитка + сверка live↔bt по входам 1-в-1.
