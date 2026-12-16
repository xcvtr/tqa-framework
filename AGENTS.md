# TQA-F — FX trading framework (AlfaForex, fibretr + grid) — live-deployable

> **⚙️ КОНФИГ ИЗ PG (с 2026-12-01):** канон стратегий — `shared.strategies` в `10.0.0.64:5432/forex`
> (`name='fibretr', version='live'`). Live-процесс стартует с `FOREX_PG_HOST=10.0.0.64 FOREX_PG_NAME=forex
> FOREX_PG_PORT=5432 FOREX_PG_USER=postgres` (только postgres видит `fx_top`; пароль не нужен — trust).
> Без этих env `main.py` падает в fallback DEFAULT_CFG — см. checkpoints/009-config-in-pg-canon.md.

> ПРОЕКТ ТЕПЕРЬ FX. Раньше здесь был TQA-M (MOEX futures) + trend_sma; они остались
> в `strategies/trend_sma`, `strategies/ir` и в истории git, но АКТИВНАЯ стратегия
> деплоя — **fibretr + grid на AlfaForex** (демо-счёт **USD**, `$2400`).
> 🔖 Handoff от коллеги (TQA-crypto): `handoff-loader-alfaforex.md` — починка/демонизация
> лоадера MT5-AlfaForex. Код в `TQA-FX-TOP/loaders/bars_catchup_container.py`, обслуживает CH `forex.bars`.

**Принцип:** Детектор читает ТОЛЬКО CH `forex.bars` (immutable сырьё), PG = state/journal.
Единственный источник сделок — ИССЛЕДОВАТЕЛЬСКИЕ модули (паритет по построению),
live-обёртка только собирает кортежи `(strat, pair, te, tx, en, st, ex, short)`. Паритет бит-в-бит.

## Архитектура (скилл trading-strategy-architecture)
```
┌──────────────────────────────┐
│ Detector (research-модули)   │ ← CH forex.bars only
│ research/h6-fibretr/         │   fibretr_mtm_amp.make_events   → фибо (импульс 5+ATR M1)
│   fibretr_mtm_amp.py         │   grid_mtm_amp.grid_trades      → грид (свинг-импульс M15)
│   grid_mtm_amp.py            │   sweep_fon_fibretr_v2.Cache    → совместимый кэш
├──────────────────────────────┤
│ Live engine                  │ ← strategies/fibretr/run_fibretr_live.py (LiveEngine)
│ MTM-цикл = ТОЧНАЯ копия      │   общий ГО mu=sum(nom/LEV)<=emod, компаунд
│ portfolio_backtest.run()     │   emod=START+REINV(eq−START)+CAP, prio фибо→грид
├──────────────────────────────┤
│ Executor (исполнение)        │ ← tqa_f/connector/exchange_mt5.py (ExchangeMT5)
│   lot=nom/1000               │   пишет сигналы в fx_top.mt5_signals; реальный мост
│                              │   в Wine-контейнере; None → dry-run
│                              │   ⚠️ имена символов у брокера с суффиксом `rfd`
│                              │   (GBPCHFrfd): мост пробует `<sym>rfd`, если
│                              │   `symbol_info` == None (cp.013 — падал весь цикл)
└──────────────────────────────┘
```

## Данные
- **CH:** ClickHouse **10.0.0.64:8123**, db=`forex`, table=`forex.bars` (M1, истинный UTC через `data_provider`; seam 2026-08-10). ~140 символов, но торгуем 13 FX-пар из `DEFAULT_CFG`.
- **PG:** PostgreSQL 10.0.0.60:5432, db=forex, schema `shared.strategies` (params, name='fibretr', version='live', колонка `yaml`), `fx_top.mt5_signals` (мост), `fx_top.mt5_account`.
- ⚠️ parquet H6 и CH — ОДНИ бары, но `parquet ts = CH ts + 3h`. Не путать со сдвигом.
- `DEFAULT_CFG` (13 пар, фибо+грид):
  ```
  pairs = eurusd,gbpusd,usdjpy,usdchf,usdcad,audusd,nzdusd,audjpy,chfjpy,eurgbp,eurjpy,gbpchf,gbpjpy
  START=2400.0  REINV=1.0  CAP=20.0  SLIP=0.0001  LEV=25.0
  risk_fibo=0.003  risk_grid=0.0015  PRIO=fibo
  ```
  Параметры ТОЛЬКО из PG (name=fibretr, version=live); `load_cfg(pg)` мержит поверх DEFAULT_CFG (только ключи из DEFAULT). Хардкод запрещён — живой конфиг из PG. `START` обязан равняться реалу демо-счёта (иначе недо-лот и ложный ROI).

## Запуск live (демо AlfaForex)
```bash
cd /home/user/projects/tqa-f/strategies/fibretr
export PYTHONPATH=.:../..:../../research/h6-fibretr
export FOREX_EXEC=1 FOREX_ROLL_DAYS=30
nohup python3 -u main.py > live.log 2>&1 &
```
- `FOREX_EXEC=1` — реальное исполнение через `ExchangeMT5`; без него dry-run.
- `FOREX_ROLL_DAYS=30` — rolling-окно (~×14 быстрее года). `FOREX_FULL_REPLAY` или `FOREX_EPOCH` — полная история (паритет-тест).
- `FOREX_EXEC=1` без `FOREX_FULL_REPLAY` → cold-start: `eng.start_ts=now`, лоты от факт. eq=START, исполняются только свежие сделки.
- **Хвост лога:** движок жив → в логе `[poll-seed] seen метим…`, `[mt5] стартовый sync выполнен`, затем `[poll] +N бар (drop=…) filled=… gate_skip=… stops=… exits=… eq=…`.

## Live-цикл (инкрементальный; паритет по построению)
1. `load_history(load_bars, pairs, epoch)` — ОДИН раз грузит историю от `FOREX_EPOCH`/rolling-окна + один `_run_mtm`. Эпоха по умолчанию — начало года (год = 4.2M баров).
2. Poll-цикл: накопить ВСЕ новые бары → **ОДНА** пересборка `recompute()` за цикл (`on_bar` только append; `on_batch` = пересборка). НЕ по-барово.
3. После прохода по всем парам — ОДИН `sync(ex)`: reconcile desired↔факт (ENTER/EXIT по разнице), идемпотентно, дедуп через `self._sent[(pair,side)]`.
4. **eq в live только от брокера:** `equity()` = equity из `fx_top.mt5_account`; модельный MTM — отдельно (`eq_model`), в `[poll]` печатается `diff`. ENTER без тикета >30 мин снимается janitor'ом из `desired`/MTM (`_reject`) — фантомов в модели нет. Дрифт филов логируется `[drift]`.
5. **🚨 Live-шторм (был):** `on_bar` на каждый бар = полный пересчёт всех 13 пар за год (~126с на пересчёт, бары каждые 60с) → CPU вечно 90-95%. Фикс: пакетная пересборка за poll + rolling 30д (детекторы каузальны → входы те же) + убран `importlib.reload(SW)` из `_grid_trades`. После фикса CPU 4-14% (poll-сон).
5. **Окно/эпоху урезать осознанно:** фибо-детектор кумулятивен (см. скилл `fibretr-tqa-f`); если ломается паритет — вернуть полную историю.

## Паритет с research (гейт перед каждым деплоем)
```bash
cd /home/user/projects/tqa-f
PYTHONPATH=.:strategies/fibretr:research/h6-fibretr \
  python3 strategies/fibretr/test_parity_eq.py    # EXIT=0 = PASS
```
- Приёмка: `filled/gate_skip/stops/exits/eq` live == REF (`portfolio_backtest.run()`), сделки фибо совпадают поштучно.
- Параметры паритета из research, НЕ из live-конфига: `START=FB.START; LEV=FB.LEV`.
- MTM-сетка 1:1: `grid = unique(concat(ts всех пар))`, фильтр `[te_min, tx_max]`.
- Равные `te` на баре: строить `tr` 8-кортежем ТОЧНО как эталон, не вводить свой ключ сортировки.
- Бит-в-бит паритет (rolling 30д): `test_parity_eq.py` EXIT=0, 372k баров.

## Метрики канона (9/13 пар, честные издержки)

> 🚨 **2026-12-09: портфельные цифры «+3000%» / READINESS недействительны** — look-ahead входа
> (`ENTRY='both'`, cp.023). Честный канон (limit-only): 2022 +396/DD 46 · 2023 +216/35 · 2024 +591/41 ·
> 2025 +1013/23 · 2026 +165/36; гейт DD≤20 не проходит. Детали: `checkpoints/024-fibretr-honest-numbers.md`.
> Пер-сделочные цифры ниже (в пипсах) от этого не зависят.
- 504,468 сделок, mean **+19.29 пп**, WR 53.8%, cross 9/9, t=10.05. Train ≤2023 +10.26 пп / OOS ≥2024 **+39.84 пп** — не деградирует.
- MTM-MDD M1 (1 лот) 181,071 USD; почти весь в xauusd. ГО 1 лот 9 пар ≈ $723k.
- Сайзинг: фикс-лот `k = 0.15·C/181071` (MDD 15%); компаунд (лот ∝ eq, кап 2-8) → MDD 8.4%, но нужен мониторинг лота. **Выбор:** фикс-лот (стабильно 15.1%) vs компаунд с капом (8.4%).
- Счёт для фибретры — **долларовый** (пары целиком FX, `pip_cost_usd` в USD; рублёвый счёт сдвинул бы числа).

## Состояние
- ✅ `run_fibretr_live.py` — LiveEngine: паритет-по-построению (research-модули), `on_bar` append + `on_batch`, `on_batch` пересборка, `_ts_of`, rolling-окно `roll_days`, `_grid_trades` без `importlib.reload(SW)`.
- ✅ `main.py` — poll-цикл: одна пересборка за poll для всех новых баров.
- ✅ `detect.py` (фибо, каузальный: ATR14 + импульс L≤5, окна входа/выхода 480 бар) и `grid_detect.py` (каузальный ~18 бар + окна 480 бар).
- ✅ `test_parity_eq.py` — паритет-тест, EXIT=0.
- ✅ Live демо запущен: 13 пар, `FOREX_EXEC=1 FOREX_ROLL_DAYS=30`, START=$2400, REINV=1.0/CAP=20, `MAXLEV=15`, CPU 4-14%, мост `mt5_bridge.py --loop` жив, счёт чист.
- ✅ `strategies/trend_sma/` — старый порт TQA-MOEX (detect/position_manager/broker/engine); остаётся, но НЕ активный деплой.
- ✅ `strategies/ir/` — IR (impulse_retrace) стратегия.
- ⏳ Реальный MT5-коннектор исполняет через Wine-мост (`fx_top.mt5_signals`); прямой `ExchangeMT5.open_position` — мост через reconcile-слой (`Signal` + `quantity`).
- ✅ **eq=брокер, janitor, drift (чекп.012, коммит 7df650b)**: `equity()` = equity из `fx_top.mt5_account`; модельный — `eq_model`; в `[poll]` печатается `eq_broker=… diff=…`; ENTER без тикета >30 мин → `REJECT` (`_reject`, вне MTM); филы логируются `[drift]`. 2026 REF: filled 1662, +1410.0%, MDD −17.95%.
- ✅ **Деплой live (чекп.020, актуализировано в cp.026)**: PG fibretr/live — `risk_fibo=0.04`, `risk_grid=0` (грид выкл), `trail_k=0.25 trail_act=0.3`, `LEV=40`, `MAXLEV=15`, `dd_prot=0.12 / dd_max=0.2 / dd_floor=0.3`, `CAP=20`, `REINV=1.0`, `diff_halt_usd=50`, `daily_stop=0`. Это и есть канон cp.024 (фибо-only, грид off, риск 0.04).
- ✅ **MINSD-фильтр в pending-лимитках (2026-12-16)**: `sync` ставил лимитки в обход MINSD → live входил в сделки,
  которые канон отсеивает (стоп < 3 спредов: usdcad 1.2пп, gbpchf 4пп, audjpy 6.4пп, audusd 3.2пп), брокер исполнял,
  движок тут же EXIT-ил (сделки нет в desired) → 8 сделок 15–16.12 все в минус, −$34.99 (баланс 2400→2377.63).
  Добавлен тот же MINSD-фильтр в `sync` + `_lim_done` (ref исполнен/снят → не переставлять: был цикл вход-стоп-вход).
  Причина вылезла после фикса expiration в мосту (до него лимитки вообще не вставали).
- ✅ **FB_X=80 (2026-12-15)**: свип X∈{55..90} на каноне (limit-only, M15, 13 пар, 2022-2026): ret/DD
  растёт с X до 80 (2022 +8592/−9.1 · 2023 +1486/−13.6 · 2024 +6255/−11.4 · 2025 +7255/−9.5 ·
  2026 +423/−13.9), после 80 провал (85: +6249/+852/+5879/+5250/+239, 90: +2082/+272/+1129/+2211/+92).
  DD монотонно падает с X. Паритет X=80: ENG == REF 727/716/214/541 (+423.2%, DD −13.93%) == свип.
  Fill rate 2026: X=70 24.3% → X=75 21.4% → X=80 18.5%. FB_X=80 в systemd-юните.
- ✅ **Канон издержек/выхода портирован в LiveEngine (cp.027)**: `SPREAD=1.0` (спред SPECS на входе),
  `SWAP=1` (свопы за ночи, среда ×3), `MINSD=3.0` (отсев сделок со стопом < 3 спредов), `XHOLD=1440`
  (выход через 1440 мин вместо конца сессии) — читаются из PG (ключи в DEFAULT_CFG), env приоритетнее PG.
  `FB_ENTRY=limit` + `FB_TF=15min` — в systemd-юните (константы модуля FB, читаются на импорте).
  Паритет на каноне (cp.029): **ENG == REF: filled=848 gate_skip=785 stops=364 exits=517, spnl 330266** (2026, 13 пар).
  ⚠️ Было: live без этих параметров гонял `both` и давал +84.7%/DD −37.4% вместо канонных +330.3%/DD −16.9%.
- ✅ **Стоп в баре входа исправлен (cp.028)**: канон = +330.3%/DD −16.91% (2026), 848 сделок, 364 стопа
  (стопы в баре входа учтены). Годы: 2022 +6813.5/−13.65 (858/493), 2023 +1432.5/−13.65 (807/488),
  2024 +5305.9/−13.49 (1157/504), 2025 +7588.6/−11.40 (776/367). Исправлено в `portfolio_backtest.py`
  и `LiveEngine._run_mtm` (симметрично).
- ✅ **forex.bars дедуплицирована (cp.029, 2026-12-13)**: 239.5M → 164.6M строк (−31%, 74.9M дублей).
  Правило: одна строка на `(symbol,time)`; на конфликтных минутах (90 184) — строка, ближайшая к предыдущей
  цене (ряд AlfaForex, проверено 1:1 с терминалом). Второй фид (Rann, офсет ~3 пп) отброшен; Rann-лоадер
  `/app/engine/fx_bars_loader.py` в контейнере `mt5-rann` переименован в `.disabled`. Бэкап —
  `forex.bars_dups_bak` (239M, удалять только по команде). Дубли искажали ATR/импульс: канон 2026
  изменился +409.1% → +330.3% (862 → 848 сделок); 2022–2025 не изменились (дублей там почти нет).
  ⚠️ Единственный писатель `forex.bars` — `update_forex_bars.sh` (AlfaForex, каждые 2 мин).
- 🚨 **Разрыв bt↔live (cp.027)**: детектор и вход по лимитке каузальны;
  Мост умеет только market (`TRADE_ACTION_DEAL`), pending нет → live входит по рынку, а бэктест по уровню;
  вход по рынку вместо лимитки даёт −94.5%/DD −94.5%. До pending-ордеров live ≠ канон.
  Детали: `checkpoints/027-canon-port-lookahead-audit.md`.
- ✅ **Трейлинг SL (чекп.019)**: `TRAILACT=0.4 TRAILK=0.25` внутри сессии. SPREAD=1: 5/5 лет DD ≤15.9% (+1603…+4217%), на ×2 все 5 лет в плюсе (2025 −24.9). В PG ключи ЕСТЬ: `trail_k=0.25 / trail_act=0.3` — трейл реально работает в live (проверено cp.026).
- ✅ **1:1 по входам (чекп.010)**: `sync` ключ `(пара,сторона,id входа)`, id=md5(strat|pair|side|entry_price)[:12] → comment `TQA-<id>`; EXIT по тикету с частичным объёмом; eq = баланс брокера + PnL после старта (`eq_offset`). ⚠️ Бары в CH отстают ~20 мин (лоадер `*/20`) → цена входа live ≠ bt.
- 🚨 **Честные цифры (чекп.024, 2026-12-09)**: после снятия look-ahead входа канон = **limit-only**
  (`FB_ENTRY=limit`), M15. Весь эдж — в трейле: без него вход убыточен (−85%), с ним 350–570%/год при DD 4–9%.
  Грид + компаунд на старом конфиге дают 396/216/591/1013/165 при DD 23–46%. **Фибo-only, грид off, риск 0.04,
  REINV=1**: 4174/1372/3571/8521/323 при DD 10.9–19.6 — проходит гейт во всех годах; 3000% в каждом году
  недостижимо (2023 упирается в 1372–1434). `both` убыточен (−70/−5/−67). ТФ: M15 > M30 > M60 > M240; M5/M1 хуже.
  Пирамидинг закрыт (`PYR_SL=be` даёт ±3%). Движок: `SWAP=1`, `PYR_SL=be`, `TDUMP` пишет `ps`.
- 🚨 **Фикс look-ahead (чекп.011, 2026-12-02)**: `make_events` проверял касание фибо одной веткой (`rmin<=lvl`) для обоих направлений → шорты входили по недостижимой цене на 1-м баре (7–38 пп в сторону профита). Short-ветка переведена на `running_max`/`>=lvl` в `fibretr_mtm_amp.py`, `fibretr_mtm_sweep{,2}.py`, `scripts/fibretr_m15_mtm.py`. Портфель: 2026 **+2687338% → +1398.8%** (MDD −17.90%), 2025 **+5.5e5% → +2175.4%** (MDD −18.35%). Live рестартован на фиксе.

## Питфоллы (кратко; полный список — скилл `fibretr-tqa-f`)
- ⚠️ **2026-12-11 переписана история git** (вычищены `results/*.csv`, `research/h6-fibretr/ptrades3/` из истории; `.git` 107 МБ → 38 МБ). Если `git pull` ругается — `git fetch --force && git reset --hard origin/main`. Бэкап до чистки: `~/tqa-f-before-purge-20261211_2307.bundle`.
- 🚨 **Паритет-харнесс обязан прокидывать live-конфиг в REF** (cp.027): `test_parity_eq.py` читает `TRAILK/TRAILACT/DDPROT/DDMAX/DDFLOOR/DAILY_STOP` из env ДО импорта `portfolio_backtest` (константы модуля). Иначе REF гоняет «голый» конфиг (trail=0, dd_prot=0) и паритет с PG-конфигом недостижим: было ENG 815 / REF 1285 на risk 0.04.
- 🚨 **Мост MT5 умирает от утечки потоков (2026-12-11)**: в контейнере `mt5` `pids.current` растёт (~429 после рестарта → упирается в `pids.max=150745` за ~10 сут), после чего `fork: Resource temporarily unavailable` и `docker exec` падает с `unable to spawn stage-2`. Мост молча умирает, счёт в `fx_top.mt5_account` стынет → сделки не исполняются. Лечение: `docker restart mt5`, дождаться `terminal64.exe`, затем `docker exec -d mt5 bash /app/launch_bridge.sh` (entrypoint мост НЕ поднимает — только MT5+VNC). Проверка: `docker exec mt5 pgrep -af mt5_bridge`, `now()-updated_at` в `fx_top.mt5_account` < 60с. ПРИЧИНА (2026-12-11): PID 1 в контейнере был `tail -f /dev/null` — не вызывал wait(), сироты от wine/MT5 копились зомби (25-30 за 5 мин) до `pids.max=150745`. Исправлено: `/entrypoint.sh` → `exec python3 /app/pid1_reaper.py` (waitpid-цикл). Скрипт переналожения после пересоздания контейнера: `~/.hermes/scripts/mt5_pid1_reaper_fix.sh`. Проверка: `docker exec mt5 sh -c 'ps -eo stat --no-headers | grep -c "^Z"'` = 0.
- 🚨 **sync: три бага исполнения (cp.025, 2026-12-11)**: (1) `_sent` не чистился, когда позиция закрылась — флаг «уже отправлял» жил вечно, и следующая сделка по той же паре/стороне с лотом ≤ прошлого молча не отправлялась → фантом в модели → diff → HALT; чистим при `k not in want and факт=0`. (2) `_reject` (4-tuple strat,pair,short,eid) сравнивался с ключом want (2-tuple) — мёртвый код; теперь проекция и только если ВСЕ eid ключа отклонены. (3) дебаунс ENTER 2 полла давал дрейф входа +3.5…+5.9 пп против bt (вход на закрытии бара): `FOREX_ENTER_DEBOUNCE=1` по умолчанию, 2 = старый анти-флап. Выход по-прежнему требует 2 полла отсутствия.
- 🚨 **Кэп плеча и TZ-дедуп (cp.026, 2026-12-11)**: (1) `room = MAXLEV*(eq_broker or eq) − mu*LEV` — НЕЛЬЗЯ брать `base`, замороженный на начале бара: в цикле `eq += pnl` по закрытиям идёт раньше входов, поэтому `base`(начало)<`eq`(после закрытий) → кэп режет 4 входа, паритет ломается (ENG 3058 vs REF 3062). В live `eq_broker`=баланс брокера (фиксирован — верно), в replay→`eq` как эталон, паритет бит-в-бит. (2) `int(b["ts"].timestamp())` на naive-datetime зависит от TZ хоста (здесь +08 → −8ч): в дедупе обоюдно сокращается, но при TZ западнее UTC даёт будущую `start` → пустая загрузка → движок молча не торгует. Оба места в `main.py` переведены на `_ts_of`.
- 🚨 **HALT на открытом профите (cp.025, 2026-12-11)**: `_eq_anchor` привязывал eq модели к **equity** брокера, а `eq_full = eq + mtm` → открытый PnL считался дважды, `diff (= eq_full − equity)` вырождался в чистый MTM. Итог: guard флэтил счёт при любом профите > `diff_halt_usd` (наблюдалось: 2 сделки +$14, потом HALT на +54 при живых позициях). Фикс: якорь на **balance** (`eq_bal`), diff = model_total − equity = `mtm − плавающий` (истинное расхождение, 0 при совпадении позиций). Плюс `diff0` пере-базируется после стартового sync (до него eq_full реплейный → diff0 уезжал в −30). Проверка: в `[poll]` при открытых позициях `diff ≈ 0`, а не равен `open_mtm`. Детали: `checkpoints/025-guard-anchor-and-sync-fixes.md`.
- 🚨 **Live держит systemd --user `tqa-f-fibretr` (Restart=always, RestartSec=20)**: `kill <pid>` НЕ останавливает — сервис поднимется за 20 с. Только `systemctl --user stop/start`. Проверять `systemctl --user show tqa-f-fibretr -p MainPID`, а не `ps | grep` (cmd = `python3 -u main.py`, слова «fibretr» в нём нет). Два инстанса = дубли сигналов.
- 🚨 **Догон старых сигналов: фильтра по `te` НЕТ (2026-12-10)**. `te` в `desired` — время ИМПУЛЬСА, а не входа: фильтр `te < exec_start_ts` резал легитимные входы (наблюдалось 2 сделки за 4 ч, счёт стоял). От догона защищает только правило «счёт пуст → `start_ts = now`»: при пустом счёте сохранять нечего, любая «открытая» сделка в модели — фантом (`diff = open_mtm` растёт до `diff_halt_usd` → guard флэтит счёт). При непустом счёте модель сверяется с фактом по `(pair,side)` — старых входов не будет. Без этого после сброса счёта движок открывает сделки давностью дни по ТЕКУЩЕЙ цене: модель и брокер расходятся (`diff`), убыток навсегда остаётся в балансе (`eq_offset`), `diff>diff_halt_usd` → guard флэтит счёт.
- 🚨 **`risk_grid=0` грид НЕ выключает на уровне сделок — и это правильно**: эталон собирает df из
  fibo+grid, и порядок pandas-quicksort по `ts_entry` (→ раздача `room` внутри бара) зависит от наличия
  grid-строк. `_grid_trades` ОБЯЗАН строить грид-сделки и при `RG=0` (паритет: 2307 филов). Торговлю
  отключает `desired`: `nom >= 1.0` — нулевые филы не идут в брокер (иначе `max(v,STEP)` = мин-лот 0.01).
  Guard `if self.RG <= 0: return []` НЕ возвращать — он ломает паритет (ENG 1514 vs REF 2307).
- 🚨 **Порядок float-операций в сайзинге = паритет**: `risk=(RF|RG)*dd_mult; nom=emod*risk/sd` — как в
  эталоне. Запись `nom=emod*risk/sd*mult` даёт другой последний бит → дребезг `room`/`mu` переключает
  нулевые филы (22 лишних / 6 пропущенных, filled 2323 vs 2307).
- 🚨 **Паритет-тест обязан фиксировать снимок баров**: ENG и REF грузят PG дважды с разницей минуты;
  лоадер дописывает бары → `grid`/`pxg` расходятся (346013 vs 346071) и появляются ложные 16 расхождений.
  `test_parity_eq.py` берёт pickle из `PARITY_BARS_PKL` (default `/tmp/pd_base/bars.pkl`).
- **Live-шторм**: не вызывать детектор на каждый бар; пакетная пересборка за poll. Диагностика шторма: `ps TIME` растёт минутами, в логе только seed, CH отвечает (`/ping` 200), новых строк нет.
- **Не эмитить ENTER из `_run_mtm`** (переоткрытие всех прошлых входов) — только `sync(ex)` по разнице desired↔факт.
- **Не урезать окно истории** для фибо без явной проверки паритета — детектор кумулятивен.
- **`filled` в `[poll]` — счётчик ОДНОГО пересчёта.** `self.cnt` обнуляется в `_run_mtm`; если растёт при одной позиции у брокера — сначала проверять это, а не брокера.
- **Алерт «бары CH отстают» в выходные — не сбой.** Watchdog пропускает пт ≥21:00 UTC, сб, вс <22:00 UTC и ролловер 21:00–21:12 (`~/.hermes/scripts/mt5_fx_watchdog.sh`). Проверка свежести: `max(time)` в CH vs `copy_rates_from_pos` в терминале — должны совпадать.
- **CH недоступность ≠ баг кода**: тяжёлые запросы висят (`HTTP:000`/пусто) при `ping 200`; отличить `timeout 15 python3 -c "…SELECT count() FROM bars…"`. Задержка вставок M1 (напр. 13:00→13:20) — внешний сборщик, не движок.
- Один вызов различает жив ли CH: `curl -s -m 15 "http://10.0.0.64:8123/?query=SELECT now()"`.
- JPY-пары: pip value USD = `contract·point/price`, НЕ `contract·point`. Признак ошибки: `|mean_usd|` в сотни раз больше `|mean_pips|`.

## Тесты
```bash
cd /home/user/projects/tqa-f && PYTHONPATH=. python3 strategies/fibretr/test_parity_eq.py   # паритет EXIT=0
PYTHONPATH=. python -m pytest tests/ -q   # (старые тесты trend_sma)
```
