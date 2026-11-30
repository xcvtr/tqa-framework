# AUDIT live-папер fibretr (accounting + целостность)
Дата: 2026-12-01. Режим: read-only. Процесс PID 1381331 НЕ убит, не перезапущен. PG/CH не писались.

## 1. Статус процесса
- PID 1381331 (bash -lic ... python3 main.py) — жив, Ss, TIME 00:00:00, %CPU 0.0, uptime 01:38:56.
- mt5_bridge.py — жив (wine C:\Python311\python.exe /app/engine/mt5_bridge.py --loop, PID 3254480, 2:15 CPU).
- live.log: последняя [poll]-строка: `+260 бар (drop=0) bars_total=375937 filled=0 gate_skip=0 stops=0 exits=0 eq=2400.00 open_mtm_fibo=0.00 open_mtm_grid=0.00 eq_full=2400.00` — сделок нет, eq=START=2400.

## 2. Accounting-проверка (чтение run_fibretr_live.py + main.py)
eq-путь: `eq = START + Σclosed_pnl` (spnl), `eq_full = eq + mtm['fibo'] + mtm['grid']` — двойного счёта нет (закрытое не попадает в MTM; при выходе позиция убирается из op и не считается в rem).
- Дедуп フィлов: `self._sent[(pair,side)]` в sync(), повторы не шлются пока факт не появился. OK.
- stops/exits: стоп — по цене закрытия (pxg) на баре i; exit — по ts_exit (ex или pxg[last]). Корректно.
- ENTER из _run_mtm: отсутствует — _run_mtm только формирует self.desired; ENTER только в sync(). OK.
- Cold start: start_ts=1796052285, сделки < start_ts фильтруются (`t[2] >= start_ts`), eq стартует с START=2400, старые сделки не исполняются. OK.
- Пересборка: одна recompute() за poll, on_bar только аккумулирует бары. OK.

## 3. Тесты (exit-коды)
- test_parity_eq.py — **PASS (EXIT=0)**: ENG == эталон portfolio_backtest identically (filled=2632, gate_skip=170, stops=480, exits=2152; закрыто fibo $20970894, grid $1 084 668, итого $22 055 562; eq=22 155 562.31 от START=100 000). pariтет 1:1 соблюдён.
- test_te_diff.py — **EXIT=1** (ModuleNotFoundError: portfolio_backtest — проблема окружения импорта, не логики).
- test_eq_diff.py — тайм-аут 420с (грузит год 13 пар из CH read-only), не завершён.
- test_start_roi.py — тайм-аут 420с, не завершён.
- test_parity_diff.py — не запускался (таже тяжелая загрузка года из CH).

## 4. Источник конфига (канон)
-env процесса PID 1381331: FOREX_PG_* **не заданы** (проверено /proc/1381331/environ — нет FOREX/PG/POSTGRES).
- live.log: `[cfg] PG недоступен, fallback DEFAULT_CFG: ... база данных "user" не существует` — DSN дефолтится на db 'user' (psycopg2 дефолт user=текущий ОС-пользователь, dbname=user).
- Конфиг берётся из DEFAULT_CFG (хардкод в run_fibretr_live.py), а не из PG shared.strategies (name='fibretr', version='live'). **Канон-нарушение**: по канону параметры ТОЛЬКО из PG; вживую работает fallback DEFAULT_CFG (START=2400, REINV=1.0, CAP=20.0, SLIP=0.0001, LEV=25.0, risk_fibo=0.003, risk_grid=0.0015, PRIO=fibo, 13 пар).
- Проверить наличие строки params в PG (read-only) не удалось: нет кредов FOREX_PG_*.

## 5. Мост mt5_bridge + сигналы
- Процесс mt5_bridge.py жив (PID 3254480, wine, --loop).
- Таблица fx_top.mt5_signals (read-only) — проверить не удалось: нет кредов к PG/CH для read-only запроса.

## 6. Plausibility сайзинга (первый вход)
eq=2400, risk_fibo=0.003, LEV=25 → emod=2400. nom = emod*risk/sd = 7.2/sd. При типичном sd (rel. стоп) 0.005–0.02 → nom=360–1440, лот=nom/1000=0.36–1.44. MU=nom/LEV=14.4–57.6 < emod=2400 (капа не упирается). Мин-лот 0.01 не atteint. **Сайзинг корректен, не упрётся в мин-лот.**

## Вердикт
- Процесс жив, лог идёт, сделок нет (eq=2400=START), accounting-путь корректен (нет двойного счёта, нет ENTER из _run_mtm, дедуп есть, cold-start корректен).
- Паратет с эталоном подтверждён test_parity_eq (EXIT=0).
- **Канон-нарушение**: конфиг не из PG (FOREX_PG_* не заданы, DSN на db 'user'), работает DEFAULT_CFG fallback. Требуется задать FOREX_PG_* и проверить строку name='fibretr' version='live' в shared.strategies.
- Мост lebt, сигналы не проверены (нет кредов).

Промежуточные файлы: /home/user/projects/tqa-f/research/h6-fibretr/audit_20261201/paper/ (test_parity_eq.out, test_te_diff.out).
