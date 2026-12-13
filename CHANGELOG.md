## [029] 2026-12-13

### Changed
- `forex.bars` дедуплицирована: 239 467 289 → 164 600 394 строк (−74.9M, −31%).
  Одна строка на `(symbol,time)`; на 90 184 конфликтных минутах — строка, ближайшая
  к предыдущей цене (ряд AlfaForex, сверен 1:1 с терминалом).
- Rann-лоадер отключён: `/app/engine/fx_bars_loader.py` → `.disabled` в контейнере `mt5-rann`.

### Fixed
- Дубли давали два бара в минуте → искажали ATR14/импульс детектора.
  Канон 2026: +409.1% → **+330.3%** (862 → 848 сделок, DD −16.91%). 2022–2025 без изменений.
- Паритет ENG==REF на чистой таблице: filled=848 gate_skip=785 stops=364 exits=517.
- Checkpoint: checkpoints/029-dedup-bars-rann-writer.md

## [027] 2026-12-12

### Added
- Канон cp.024 в `LiveEngine`: `SPREAD` (спред SPECS на входе), `SWAP` (ночи, среда ×3),
  `MINSD` (отсев стопов < 3 спредов), `XHOLD` (выход через 1440 мин) — из PG, env приоритетнее.
- `FB_ENTRY=limit` + `FB_TF=15min`: systemd-юнит и setdefault в `main.py` до импорта движка.
- Канон-параметры в стартовой строке `live.log`.
- Watchdog моста MT5 в cron `*/2` (мост был мёртв 6 ч, счёт стынул).

### Fixed
- `op[11]` хранил индекс `i0` вместо ts входа → своп считался от 1970 и давал −$1.05M на сделку.
  Добавлен `op[12] = ts входа`.
- Паритет на каноне: ENG == REF `878/774/337/541`, spnl 518453.

### Audit
- Look-ahead: детектор/вход по лимитке каузальны; найден непроверенный стоп в баре входа
  (+518.5/−9.22 → +409.1/−16.88).
- Разрыв bt↔live: мост только market; вход по рынку вместо лимитки −94.5%/DD −94.5%.
- Checkpoint: checkpoints/027-canon-port-lookahead-audit.md

## [026] 2026-12-11

### Fixed
- Кэп плеча: `room = MAXLEV*(eq_broker or eq) − mu*LEV` (было от реплейного `eq` при `emod` от баланса брокера).
- TZ-мина в дедупе баров: `int(b["ts"].timestamp())` → `_ts_of` (naive=UTC; `.timestamp()` брал TZ хоста).
- `_eq_anchor`: `0.0` баланса больше не считается «нет данных» (`is not None`).

### Changed
- В git добавлено рабочее состояние research-движка (SWAP/PYR/UTIL/MAXLEV) — на нём снят паритет.
- Checkpoint: checkpoints/026-code-audit-cap-tz-parity.md

## [025] 2026-12-11

Убран корень ложного HALT: `_eq_anchor` привязывал эквити модели к **equity** брокера, а `_run_mtm`
затем прибавлял MTM → открытый PnL считался дважды, `diff` вырождался в чистый MTM, и guard флэтил
счёт при любом профите > `diff_halt_usd` (наблюдалось +54.39 при двух живых позициях).
Якорь переведён на **balance** (`eq_bal`), `diff = mtm − плавающий` (0 при совпадении позиций),
`diff0` пере-базируется после стартового sync (раньше уезжал в −30.55).

Три бага исполнения в `sync`:
- `_sent` не чистился при закрытии позиции → следующая сделка по той же паре/стороне с лотом ≤ прошлого
  молча не отправлялась (фантом → diff → HALT);
- `_reject` (4-tuple) сравнивался с ключом want (2-tuple) — мёртвый код; теперь проекция `(pair,short)`
  и только если все eid ключа отклонены;
- дебаунс входа 2 полла давал дрейф +3.5…+5.9 пп против bt: `FOREX_ENTER_DEBOUNCE=1` по умолчанию.

Паритет: MAXLEV=0 → +195.9%/DD −16.81% (3299 filled), MAXLEV=15 → +183.2%/DD −12.22% (3062 filled,
gate_skip 256); ENG ↔ REF поштучно. Обе цифры in-sample.
См. `checkpoints/025-guard-anchor-and-sync-fixes.md`.

## [020] 2026-12-06

Деплой fibretr в live: PG `shared.strategies` (fibretr/live) — `risk_fibo 0.003→0.0125`, `risk_grid 0.0015→0.00625`,
`trail_k=0.25 trail_act=0.4`, `dd_prot=0.12 dd_max=0.20 dd_floor=0.3`, `daily_stop_pct 0.06→0`, `diff_halt_usd 15→50`.
Сервис `tqa-f-fibretr` перезапущен, `load_cfg` читает все ключи, `.halt_state` пере-привязан (сдвиг модель/брокер +14.97).
Риск 0.0125 выбран как максимум с худшим MaxDD −17.9 (2026) при DD≤20; 0.010 давал −15.9.
Дневной стоп выключен по замеру: 2025 −9.3% ROI без улучшения DD.
См. `checkpoints/020-deploy-fibretr-risk0125-trail.md`, `strategies/fibretr/READINESS.md`.

## [019] 2026-12-06

Трейлинг SL был в конфиге, но не срабатывал: `TRAILACT=1.0` = активация после хода в 1
стоп-дистанцию (~33–40 пп), а медианный ход сделки 11 пп → стопов всего 6.7%, остальное
выход по часам. Рабочие параметры: **`TRAILACT=0.4 TRAILK=0.25`** (активация ~13 пп, трейл ~8 пп)
при сохранённом сессионном выходе. Парное сравнение (те же флаги, SPREAD=1): 2022 +88.7/−27.33 →
+2961.6/−12.50, 2023 +885.4/−18.31 → +4217.4/−9.96, 2024 +181.1/−23.26 → +2802.2/−8.76,
2025 +57.7/−25.29 → +2789.0/−15.87, 2026 +772.5/−16.60 → +1603.8/−15.11. На SPREAD=2 без трейла
3/5 лет убыточны (DD до −36.9), с трейлом все 5 в плюсе (2025 DD −24.9 — единственный за лимитом).
Выход по трейлу без сессионного закрытия отброшен: DD −45.8/−30.0/−44.1. Пер-сделочно 2026:
медиана +0.6 → +4.2 пп, WR 51.4 → 60.7%, средняя +5.9 → +4.9 (трейл срезает хвосты).
В live НЕ задеплоено: ключей `trail_k/trail_act` в PG нет → работает `trail_k=0`; плюс в PG
`risk_fibo=0.003` против 0.010 в прогонах.

## [018] 2026-12-05

Два ложных фантома в live и ложный алерт watchdog. (1) `self.cnt` не обнулялся в
`recompute()` — `filled` рос на каждом полле (1→3→5…) при одной позиции у брокера;
обнуление в `_run_mtm` (`3dd0495`). (2) Watchdog `fa0b2508134e` алертил «бары CH отстают»,
когда рынок закрыт (пт ≥21:00 UTC, сб, вс <22:00 UTC, ролловер 21:00–21:12) — добавлено
расписание рынка (`c7cbf36` в `~/.hermes`). Бары при этом свежие: CH и терминал MT5
показывают один и тот же бар, TZ проверен по NFP.

## [017] 2026-12-04

Реалистичная модель стопа: `STOPMODE=touch` (дефолт) — триггер по проколу, исполнение
по уровню стопа, как реальный стоп-ордер. `close` — старое поведение, `x` — стресс по
экстремуму. Паритет ENG↔REF сохранён (K=0 +904.3%, K=15 +730.2%). Свип MAXLEV на touch:
K=20 +831.5/−9.06, K=15 +730.2/−7.64, K=12 +606.9/−7.32, K=10 +492.0/−7.55. Все прежние
цифры с дефолтом close устарели. Движок не задеплоен (`.halt_state`).

## [016] 2026-12-04
### Fixed
- 🚨 **TZ-баг эталона: naive `.timestamp()` уводил сетку цен на 8 ч** (`portfolio_backtest.py:88`). `b['ts']` — naive datetime, `.timestamp()` трактует его как локальное время (+08), а движок считает naive как UTC. Итог: вход филился на бар +8 ч, окно стопа сдвинуто → у эталона вдвое больше стопов (612 vs 297), 218 сделок с `i1<=i0` молча выпадали. Фикс: `replace(tzinfo=utc).timestamp()`.
- Кэп плеча в движке считался от `base` (eq до выходов бара), в эталоне — от `eq` после выходов (5 сделок). Фикс: `room = MAXLEV*eq - mu*LEV`.
- `test_parity_eq.py` брал `MAXLEV` из `DEFAULT_CFG` (прод 15) → прогон «без кэпа» молча шёл с кэпом. Теперь из env.
### Fixed (свип)
- `os.environ.get('STOPX')` истинно при `STOPX=0` — первый прогон свипа гнал всё в стрессе (база +622% вместо +1043%). Выключать через `STOPX=""`.
### Notes
- **Паритет бит-в-бит:** MAXLEV=0 → ENG 3616/64/297 = REF; MAXLEV=15 → ENG 3180/500/246 = REF, eq 928 704.13 совпал до цента.
- Прежние цифры свипа (+3391% при K=0, +2027% при K=15) сняты на сдвинутых данных — **недействительны**.
- Свип 2026 на исправленном эталоне: K=0 +1043.9/−11.18; K=20 +944.5/−9.06; **K=15 +829.0/−7.64 (DDhl −8.81, util 38%)**; K=12 +674.5/−7.32; K=10 +544.5/−7.55.
- Стресс STOPX=1: K=20 +601.4/−14.94; K=15 +555.4/−11.55 (DDhl −12.70); K=12 +475.7/−10.31.
- MAXLEV=15 подтверждён: цена −12% прибыли против K=20, взамен +0.9 пп DD под стрессом и запас до стопаута 4.63% vs 2.98%.
- Checkpoint: checkpoints/016-tz-naive-timestamp-parity.md

## [015] 2026-12-04
### Fixed
- 🚨 **Фибо-филл искался до конца всей истории, а не до конца сессии** (`fibretr_mtm_amp.make_events`): `ts_entry` уезжал за `ts_exit` (116 из 243 событий), движок их молча выбрасывал (`i1<=i`) → терялась половина входов, а набор сделок зависел от объёма загруженного будущего → **live≠bt**. Фикс: `end_pos=searchsorted(tss,end_ep)-1`, min/max только по `[t+1:end_pos]`. После фикса 230/230 валидны.
- Паритет 03.12 восстановлен: тестер и live дают одни и те же 6 сигналов (usdcad, gbpchf×2, audusd, audjpy, eurgbp).
### Added
- **Стоп-кран** `main._guard` + `.halt_state`: `daily_stop_pct` (по eq на открытие UTC-дня) и `diff_halt_usd` (уход `eq_model-eq_broker` от базы `diff0`). Сработал → `desired=[]`, всё закрывается, входов нет до следующего дня. Пороги в PG: 6% / 15 USD.
### Notes
- 2026 после фикса: ret +3421%, MaxDD −22.51% (было хуже лимита 20%), worst день −14.24%, 8/287 дней хуже −5%.
- Сброс на старт: `.live_state.bak-20261204`, start_ts=1796346236, `eq_offset=-55.30` → eq=2344.70 (= брокер), START=2400 номинал.
- Checkpoint: checkpoints/015-fibretr-fill-session-guard.md

## [014] 2026-12-03
### Fixed
- 🚨 **Live-синк плодил позиции: ключ `(pair,dir,eid)` → `(pair,dir)`.** `_eid` считается от цены входа, rolling-окно сдвигается каждый poll → eid дрейфует → позиция «теряется» → 67 ENTER на 3 позиции. Теперь eid только в сигнале.
- `get_positions`: ref из `signals` по тикету приоритетнее обрезанного комментария EA (`TQA-208a8f8a-6d3`).
- Дебаунс 2 poll'а на ENTER/EXIT — граница окна больше не флапает сделки каждые 30 с.
- Снят пропуск «чужих» позиций (ADOPT) — лишний объём закрывается.
- **`eq_offset` ставился после `load_history`** → стартовый sync считал eq без якоря (+39). Теперь ставится до посева.
- `start_ts` персистится в `.live_state` — рестарт не делает cold-start с нуля.
### Notes
- Живой прогон: стартовый `diff=-2.58` (было +39), устойчиво −3.5…−4.4 при `open_mtm` −1.7…−2.0 (остаток = swap/комиссия + drift). 0 ENTER/EXIT после рестарта.
- Checkpoint: checkpoints/014-live-sync-eid-drift-debounce-anchor.md

## [013] 2026-12-03
### Fixed
- 🚨 **Мост MT5 падал на `gbpchf`, убивая цикл на часы.** GBPCHF/CHFJPY отсутствовали в `MT5_SYMBOL_MAP` → мост спрашивал у терминала `GBPCHF` вместо `GBPCHFrfd` → `symbol_info_tick()` = None → `AttributeError: 'NoneType' has no attribute 'ask'` → 4ч47м простоя (08:20:52 → 12:49 UTC), 8 ENTER сняты janitor'ом.
- `mt5_bridge.py`: fallback на `<symbol>rfd`, если `symbol_info` == None; `try/except` вокруг `execute_signal` — один битый символ больше не валит весь проход. Залито в контейнер, md5 сверен, живой прогон чистый.
### Changed
- `research/h6-fibretr/portfolio_backtest.py`: `symcap` (кап `Σ лот по символу ≤ 1 риск`) + env `AB=1` (оба варианта за один детект). **Тест: кап ОТКЛОНЁН** — 2025 +2175%→+603% (DD −18.19→−15.23), 2026 +1440%→+366% (DD −17.95→−16.17); −73% прибыли за −1.9 пп DD. Live остаётся на каноне.
### Notes
- Разбор equity: −22.30 за два дня (−0.9%), из них USDCHF тремя пирамидными ногами −36.99 — штатный хвост канона, не дыра.
- Checkpoint: checkpoints/013-bridge-rfd-fix-equity-breakdown-symcap-rejected.md

## [012] 2026-12-02
### Fixed
- **Live eq = счёт брокера, всегда.** `equity()` возвращает `eq_broker` (equity из `fx_top.mt5_account`), а не модельный реплей; модельное значение живо отдельным полем `eq_model`. В каждой строке `[poll]` печатается `eq_broker=… diff=+X.XX` — расхождение модель↔брокер видно на каждом баре.
- **Janitor зависших ENTER.** Мост берёт только `created_at < 30 мин`; сигнал старше TTL без тикета не исполнится никогда. Теперь `sync` снимает его (`REJECT …`) из `desired` и из MTM (`_reject`), т.е. фантом не живёт в модели (раньше так набежало +120 USD).
- **Drift-лог по входам:** `[drift] pair SIDE eid model=… fill=… drift=±Np` — фактическое проскальзывание каждого фила против модели (единица: пункт, знак + = фил хуже).
- Почищены 3 висящих `ENTER chfjpy` (processed_at), pending=0. Счёт брокера НЕ сбрасывался: баланс — единственный ground truth аудита.
- Checkpoint: checkpoints/012-live-eq-broker-and-janitor.md

## [011] 2026-12-02
### Fixed
- 🚨 **Look-ahead в fibretr**: касание фибо-уровня проверялось одной веткой для обоих направлений (`rmin <= lvl`) → у шортов вход срабатывал на первом баре после импульса по цене, которой рынок не касался (7–38 пп в сторону профита). Short-ветка: ретест по `running_max`, пробой по `running_min`.
- Файлы: `research/h6-fibretr/fibretr_mtm_amp.py`, `fibretr_mtm_sweep.py`, `fibretr_mtm_sweep2.py`, `scripts/fibretr_m15_mtm.py` (в `portfolio_fx.py`, `roi_year_fx.py`, `recalc_cost.py`, `fibretr_backtest*.py` ветка уже была двусторонней).
- PnL портфеля: 2026 **+2 687 338% → +1398.8%** (fills 2638→1657, MDD −16.38→−17.90%); 2025 **+5.5e5% → +2175.4%** (MDD −18.35%). «Сотни %/год» статьи были артефактом этого бага.
- Аудит live: `eq_full` модели был завышен на +120.26 USD (2517.73 vs 2397.47) — те же фантомные шорты. Исполнение/лоты/MTM корректны.
- Live рестартован на фиксе; cold start закрыл фантомы (реализовано ≈ +21 USD).
- Checkpoint: checkpoints/011-fibretr-directional-fib-touch.md

## [010] 2026-12-01
### Changed
- Исполнение **1:1 по входам**: `sync` ключуется `(пара, сторона, id входа)`, id = md5(strat|pair|side|entry_price)[:12]; каждый вход = отдельная позиция со своим тикетом и выходом.
- Мост `mt5_bridge.py`: ENTER пишет `ref` в comment `TQA-<id>`; EXIT закрывает КОНКРЕТНЫЙ тикет с частичным объёмом (`positions_get(ticket=…)`); дедуп по `ref` вместо «уже в позиции»; `MAX_POSITIONS` 10→40; no-tick guard (мост умирал на `tick=None`).
- `fx_top.mt5_signals`: колонки `ticket`, `ref`; `mt5_account.positions[]` отдаёт `comment`.
- Честный equity: `eq = баланс брокера + PnL после старта` (`eq_offset`), догон `FOREX_START_TS` больше не подмешивает несуществующие сделки (2418 vs 2381 → 2376.35 = 2376.35).
- Checkpoint: checkpoints/010-fibretr-live-1to1-per-entry.md

## [009] 2026-12-01
### Changed
- Канон-конфиг fibretr перенесён в PG (`shared.strategies`, db=forex 10.0.0.64): таблица + строка `name='fibretr' version='live'`; GRANT для `user`.
- Live-процесс перезапущен и читает конфиг из PG (`FOREX_PG_USER=postgres` — доступ к `fx_top`); fallback DEFAULT_CFG устранён.
- Аудит live-папер-трейдера: accounting-путь корректен (eq=START+Σclosed, дедуп `_sent`, паритет PASS); найден и закрыт config-дефект.
- Checkpoint: checkpoints/009-config-in-pg-canon.md

## [007] 2026-11-29
### Added
- Общая надстройка: портфельный ГО-агрегатор (`portfolio_backtest.py`) для фибо + pullback на
  ОДНОЙ кривой equity: единый котёл, общий пул маржи `mu`, гейт `mu+nom/LEV≤eq`, компаунд.
- Три арбитража порядка при конкуренции за маржу: PRIO=fibo vs PRIO=fcfs (разница ≈2%, MDD идентичен).
- Результат (фибо CMP 0.003 + pullback CMP 0.0015, без pyr на pullback):
  2026 +2.40e9%/−16.2%, 2025 +5.5e5%/−18.35%. MDD≤20% оба года. Реты = компаунд-артефакт.
  ⚠️ **ОПРОВЕРГНУТО в [011]**: числа получены с look-ahead в short-ветке (касание фибо по running min).
  После фикса: 2026 +1398.8%/−17.90%, 2025 +2175.4%/−18.35%.
- Пирамидинг на pullback мёртв во всех направлениях (fwd/retr/both): MDD −60…−164%, свип OOM.
  retr (ри-тест микро-откатов на M1) = «понизить ТФ»: микро-откатов слишком много → лавина догрузок.
- Управление риском pullback: фикс. стоп `sa·ATR`, `nom=eq·0.0015/sd`, только компаунд, без pyr/трейла.
- Фикс багов: pandas `None→NaN` у фибо exit_pr (→sentinel `ex>0`); импорт fibretr_mtm_amp
  жрал argv[2] (риски → env RISK_F/RISK_G).
- Checkpoint: checkpoints/007-multi-strategy-go-aggregator.md

## [006] 2026-11-29
### Changed
- Усилители свипнуты ОТДЕЛЬНО по стратегиям (фибо/грид, 13 чемпионов).
  Фибо: компаунд RISK 0.003 → 2026 +4438%/−15.3%, 2025 +2209%/−12.9% (сильнейший честный усилитель).
  CMP+PYR: MDD-гейт≤20% держит только риски≤0.002, ROI = компаунд-артефакт, не деплой-цифра.
  Грид: компаунд 0.0015 единств. в гейте (+113%/−10.6%, +99%/−18.4%); пирамидинг противопоказан (MDD 21–64%).
  Трейлинг на гриде пропущен (exit фиксирован TP/стоп, эффект ≈0).
- Одновременность сделок фибо vs грид: ~16.4%/13.2% времени обе открыты, 443/290 перекрытий по тикеру,
  доминирует SAME-SIDE (s,s). → Статический делёж ГО долями НЕ корректен; нужен общий ГО-агрегатор по совокупности.
- Фибо игнорирует `PRES_YEAR` (читает RISK из argv[7]) — свипы по годам раздельно/флагом.
- Checkpoint: checkpoints/006-amplifiers-per-strategy-go-simultaneity.md
### Result
- Финальные конфиги усилителей: фибо CMP 0.003; грид CMP 0.0015.

## [005] 2026-11-28
### Changed / Fixed
- Грид на чемпионах: найден look-ahead во входе `grid_mtm_fullgo.py::grid_trades` (`lo[j]<=lev` без пересечения). Исправлен каузально (gap-through: SHORT `hi>=lev and lo<=lev`).
- `fibretr_mtm_sweep2.py`: пары через env `PRES_PAIRS`.
### Result
- Честное сравнение на 13 чемпионах (RISK 0.003): Фибо +1204.6%/−7.4% (2026), +1081.3%/−4.4% (2025); Грид +165%/−13.99% (2026), +244.7%/−10.22% (2025). Фибо доминирует при риск-паритете.
- Усилители не применялись (чистый сигнал, подтверждено кодом).
- Checkpoint: checkpoints/005-grid-vs-fibo-champions-causal.md

## [20261128_grid_v3_per_ticker] 2026-11-28
### Added
- per_ticker_sweep.py: свип 140 AlfaForex по grid-v3 causal, MTM каноном, ROI от капитала, свопы в MTM
- forex медианный OOS +51% (лидер по массовости/стабильности); крипто/энерго выше но шум (2-3 тикера)
- Оптимум causal: satr=1.0/depth=0.382; прод-канон satr=2.0 (стабильней IS↔OOS)
- Свопы учтены = 0 (скальп не переносит через полночь)
- Checkpoint: checkpoints/004-grid-pullback-per-ticker-sweep-forex.md

## [20261128_grid_v3_causal] 2026-11-28
### Changed
- grid_v3: каузальный детект импульса (без зигзага) — потоковый свинг, без idxmax; IS/OOS causal vs zigzag в 2.5× лучше
- Фильтр стоп≥5×спред обязателен (экзотика eurdkk/usdtry — неисполнимые стопы)
- Fix MTM gate: при нехватке ГО skip вместо полного плеча (было раздувало DD до 18%)
- Checkpoint: checkpoints/003-grid-v3-causal-impulse-detector.md

## [20261125_h6_fibretr_extra25] 2026-11-25
### Added
- Добор 25 символов AlfaForex вне канона 115 (акции РФ/US, индексы, нефть) — ampl_seq5 → ptrades6
- Спреды оценочные по-аналогу (alfaspecs/EXTRA25.json), 25/25 прогнано
- Прибыльные (лучший cfg): enpg pyr +692% (CAGR 30%, MDD 2.2%), magn +296%, trnfp +164%,
  ozon +139%, plzl +132%, akrn +126%, pikk +96%, n225 +52%. Все pyr, cap-bound (плечо 1:20)
- Universe 140 символов forex.bars теперь прогнан полностью (115 канон + 25 добор)
- Checkpoint: checkpoint/20261125_h6_fibretr_extra25.md

## [001] 2026-11-20
### Changed
- Тройной своп среда→четверг реализован (engine.py close-блок): `swap × (nights + triple_nights×2)`
- TRIZ-патчи (site-size, ATR-гейт, ratchet) удалены — отклонены по ROI/DD
- Спека расширена до 46 инструментов (forex_specs.py), починен QUOTE_MAP
- Champion обновлён: **+160.7%, DD 14.86%, 181 сделка** (risk 0.020, triple swap)
- Checkpoint: checkpoints/001-trend-sma-xau-limit-order-opt.md

## [20261120_fx_verdict] 2026-11-20
### Conclusion
- Протестированы 4 подходы (canal, cross-pair lag, momentum, усилители) на честном OOS
- Ни один не дал стабильного ROI>20%/год при M1 MDD<15%
- Canal: IS 2025 +32% → OOS 2026 −11% (развал)
- Lag eurgbp→gbpusd: спред съедает (222% от gross); честно +11.7%/5.6%
- Momentum USDJPY z3.0: OOS +34.6% но IS ~0 → перефит
- Вывод: FX intraday потолок ~10-15%/год при жёстком M1<15%; «сотни %» = перефит/артефакты
- Checkpoint: checkpoint/20261120_fx_verdict.md

## [20261120_ir_canal_rejected] 2026-11-20
- Canal mean-reversion отклонён: OOS 2026 развалился (GBPUSD −11%, EURUSD −16%)

## [20261120_canal] 2026-11-20
### Added
- Canal strategy (z-score mean-reversion) — новый подход для FOREX
- EURJPY 8H 5× +1671%/M1 13.1% ✅ (top find)
- EURJPY 6H 5× +1501%/12.8% ✅
- TF×hold sweep — full table above 95% ROI/MDD
- Checkpoint: checkpoint/20261120_ir_canal.md

### Results
- **Top single**: EURJPY 8H h6 r5× ROI +1671%, M1 MDD 13.1%, WR 59.7%, 380 trades
- **Portfolio**: EURJPY+USDJPY 4.5× ROI +119.8%/M1 14.5%
- CAGR ~+400%/год

### Fixed
- Старые script'ы: pnl double-count, w=48 lookahead, SL=1.5% too tight
- tf_hold_sweep.py: tuple access in SPECS

## [20261119] 2026-11-19
### Added
- IR strategy optimization: trailing SL code integration, ticker selection (audusd→audjpy)
- i-parameter sweep (12/24/36/48) — i=48 optimal
- Kanban-based systematic optimization (3 columns, 7 tasks)
- Checkpoint: checkpoint/20261119_ir_optimization.md

### Changed
- `strategies/ir/detect.py`: trailing stop now functional (peak tracking, pyramid limiting)
- `scripts/ir_pnl_tracker.py`: audusd → audjpy
- `scripts/ir_pnl_tracker_v2.py`: audusd → audjpy

### Results
- SUM ROI: +48.54% → +292.42% (+502% improvement)
- AVG MDD: +5.99% → +4.61% (-23% lower)
- ROI/MDD ratio: 2.03 → 9.05 (+346%)
- Trades: 878 → 2345 (+167%)
## checkpoint 008 — аудит look-ahead/завышения pnl + выбор реинвест-режима
- Аудит каузальности: оба детектора строго `range(t+1,..)` (вход после импульса), фибо `accumulate(t+1)`, MTM-DD на M1. Look-ahead НЕ найден.
- Slippage 1-2bp: пренебрежимо в обоих годах (TP/стоп далеко от входа, 2bp=<0.1% влияния). Структура TP/стоп гасит спред.
- max_util=100% при полном компаунде (гейт упирается).
- Разница гигантских ретов = компаунд (легитимен), НЕ фейк. Edge без реинвеста: 2026 +1367%, 2025 +1151% (фикс лот), WR 68%.
- Выбран реинвест 1+2: REINV (доля прибыли на компаунд) + CAP (кап базы в кр START).
  Champion REINV=1.0 CAP=20: 2026 +21413%/MDD-15.5%, 2025 +18359%/MDD-11.9%.
- Вариант 3 (EWMA-сглаживание eq) НЕ работет: MDD 16.2->16.3%, ret без изменений. Отброшен.
- Флаги в portfolio_backtest.py: NOCOMP, REINV, CAP, EWMA, SLIP.
