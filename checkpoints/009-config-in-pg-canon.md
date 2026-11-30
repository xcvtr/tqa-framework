---
title: "Аудит live-папер fibretr + канон-конфиг в PG (данные в PG, а не DEFAULT_CFG)"
checkpoint: 009
date: 2026-12-01
tags: [checkpoint, tqa-f, h6-fibretr, fibretr, live, audit, config-pg, accounting]
---

# Чекпойнт 009 — Аудит live-папер fibretr + канон-конфиг в PG

## Состояние (факт на диск)
- **live-папер фобрет работает**: PID **3814140** `python3 main.py` (nohup bg, `FOREX_EXEC=1`, `FOREX_ROLL_DAYS=30`, `FOREX_PG_HOST=10.0.0.64`, `FOREX_PG_NAME=forex`, **`FOREX_PG_USER=postgres`**). Poll идёт: `bars_total=380779 filled=0 eq=2400.00` (сделок нет, eq=START). Мост `mt5_bridge.py` (PID 3254480, wine) жив.
- **Канон-конфиг в PG** (`10.0.0.64:5432/forex.shared.strategies`): создана таблица, строка `name='fibretr' version='live'` (JSON DEFAULT_CFG: 13 пар, START=2400, REINV=1, CAP=20, SLIP=0.0001, LEV=25, risk_fibo=0.003, risk_grid=0.0015, PRIO=fibo). GRANT SELECT/INSERT/UPDATE/DELETE для `user`.
- **Процесс читает конфиг из PG** — fallback DEFAULT_CFG устранён (в логе больше нет `[cfg] PG недоступен, база "user" не существует`).

## Критичные находки (аудит, accounting read-only)
- **Accounting-путь корректен**: `eq=START+Σclosed`, `eq_full=eq+mtm`, двойного счёта нет; ENTER только из `sync()`; дедуп `_sent[(pair,side)]`; cold-start фильтрует `t>=start_ts`; одна recompute() за poll. Паритет с эталоном подтверждён `test_parity_eq` (EXIT=0, filled=2632, eq=22 155 562.31 от START=100k).
- **Config-дефект (исправлен в этой сессии)**: без `FOREX_PG_*` `load_cfg` дефолтит DSN на db `'user'` (psycopg2: dbname=OS-user) → падение → fallback DEFAULT_CFG. Т.е. канон Pб нарушался молча.
- **Сайзинг корректен**: emod=2400, nom=7.2/sd → при sd 0.005–0.02 лот 0.36–1.44; MU=14.4–57.6 < eq; мин-лот 0.01 не упрётся.

## Грабли (важно для будущих сессий)
- **`FOREX_PG_*` читают СРАЗУ И `load_cfg` (конфиг), И `ExchangeMT5` (мост/сделки)**. Поэтому `FOREX_PG_USER` должен быть НЕ `user` (нет доступа к схеме `fx_top`), а **`postgres`** — только он имеет SELECT на `fx_top.*` и владеет `shared.strategies`. Пароль не нужен — trust по локальной сети (psycopg2 с `password=''`).
- Старый процесс (1381331/1381534) игнорил SIGTERM — только SIGKILL (`kill -9` + добивание сироты).
- Рестарт live: старый PID полностью убирать, потом `nohup bash -lic 'set +m; cd strategies/fibretr; export PYTHONPATH=.:../..:...; <env>; python3 main.py > live.log 2>&1'`.

## Открыто
- Сделок ещё нет (filled=0) — наблюдение: появится filled>0 → отчитаться.
- `user@10.0.0.60/forex`: нет USAGE на schema shared (не критично — канон в 64/forex).
- Чтение канона из PG под `user` (не postgres) не проверялось процессом; грант на `shared.strategies` выдан — но `fx_top` остаётся за postgres.

## Файлы
- `strategies/fibretr/run_fibretr_live.py`, `main.py`, `tqa_f/connector/exchange_mt5.py` — live-обвязка (untracked,новые).
- `research/h6-fibretr/audit_20261201/` — audit_report.md, VERDICT.md, логи/статы тестов (untracked).
- `checkpoint/live_fibretr_2026-11-30.md` — ранний чекпойнт (PID 652799 — устарел, актуален 3814140).
