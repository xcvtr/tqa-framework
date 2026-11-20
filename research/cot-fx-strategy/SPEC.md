---
name: cot-fx-strategy
description: "COT (Commitment of Traders) forex strategy — extreme speculative positioning as regime gate + follow-through edge"
status: pre-registration (до прогона)
date: 2026-11-21
source: forexia-cot package (CFTC COT weekly non-commercial net positions, EUR/GBP/JPY/CHF/CAD/AUD/NZD/USD-DXY/XAU)
trigger: "Use when starting COT-based FX research brick — spec first."
---

# COT FX Strategy — Pre-registration Spec

## Step 0 — Data Mapping (Step 0 per research-pre-registration)
- COT symbols: EUR, GBP, JPY, CHF, CAD, AUD, NZD, USD (DXY), XAU (gold)
- Data source: `forexia-cot` package, `cot.get_cot(sym, since='2010-01-01')`
- Columns per weekly report: `date` (Tuesday), `open_interest`, `long`, `short`, `net`, `net_pct_oi`
- TZ: all dates = Tuesday of week (CFTC release convention) — convert to ISO week start (Monday) for bar alignment
- Annual epoch split: `date` → year (2010–2026), each year has ~52 weekly records
- Step 0 check: count weekly bars per symbol per year (verify ~52 × years consistency)

## Mechanism
- **COT extreme positions as regime gate**: `|z-score(non-commercial net)| ≥ 2.0` vs 10-year rolling mean/std of weekly net per symbol
- **Follow-through edge**: Return on next-bar (next weekly Monday close vs prior Friday close) after extreme COT regime
- **Signal logic**:
  1. Compute `z = (net - rolling_mean) / rolling_std` on weekly net per symbol, 10-year window
  2. If `|z| ≥ 2.0`: signal = direction = sign(z)
  3. Hold: 1–4 weekly bars (next 1–4 trading days), entry next-bar open
  4. Exit: after N bars or stop at 1% intraday adverse move (FX convention)

## Data / TZ-канон
- Weekly COT data (already in UTC-Tuesday convention, no extra TZ shift needed — CFTC reports Tuesday positions)
- Convert to daily bars: Monday→Friday per week; use `date` Tuesday as week anchor
- No additional TZ correction (CFTC always uses same weekday convention)
- Annual epoch splitting mandatory (death-patterns.md §13): breakdown by years 2010–2026

## Anti-reincarnation (pre-screen ≤ 2 min, без модели)
- |corr| (COT net ↔ forward 1-week return) ≤ 0.03 → СТОП, полный бэктест не гонять
- Стабильность знака z по годам: знак med не флипает через ≥2 независимых эпохи (не доминирующий год)
- Если эдж держится только в одном году (например, 2025 bull rally) — режим-артефакт, не стратегия

## Pre-registration gates (записано ДО прогона)
- [ ] Есть ли штатный путь (YAML-движок / канбан / opencode)? Да — через эту SPEC.
- [ ] TZ сверить попарно фактом запроса (COT date = Tuesday, no extra conversion).
- [ ] Свежесть данных — count баров за окно: 52×лет.
- [ ] Per-symbol + портфельный MTM DD (NЕ per-position — систематически занижает в 4-5×).
- [ ] Вердикт = коммит SPEC + лог +结果 (результат) — self-report не считается.

## Пост-фактум проверки (после прогона)
- Вердикт → каталог смерти (`death-patterns.md`) если мёртво.
- Лиды НЕ отбрасывать: «слабые, не тюнить» → занести в `hypothesis-status.md` след волны.
- Вторая волна обогащённо: следующий набор гипотез строится поверх выводов первой волны — какие оси выжили, какие состояния недосчитаны, какие клетки пусты.
- Протокол фальсификации (обязателен ДО отчёта):
  1. Pre-registration (уже зафиксировано в шапке SPEC).
  2. Режим ex-ante [:i] — считать только по данным до сигнала (`[:i]`).
  3. Дефляция: сплит режима + кросс-тикер + walk-forward + Бонферрони по N.
  4. Baseline обязателен: сравнить с наивным тем же экстремумом БЕЗ COT-гейта.
  5. Кластеризация: события в пределах ~10 календарных дней = один эпизод; t считать по кластерам, не по сырым n.
  6. Режим → edge, не наоборот: COT-разбиение — условная переменная, механизм — цена/объём.
  7. Комиссия: 0.05% round-trip always (MOEX-канон; для крипты — slippage/спред). ⚠️ На FX фикс НЕ годится: cost = measured spread символа.
  8. Скептицизм: «найдено» → реплицировать 1:1 независимым скриптом.

## Проверка готовности перед ресерч-прогоном
- [ ] Гипотезы списком в `references/hypothesis-status.md` с дизайном.
- [ ] Генератор `scripts/gen_hypothesis_task.py` покрывает ВСЕ гипотезы из status (сверка 1:1 до запуска).
- [ ] Для каждой гипотезы есть канбан-задача, run-скрипт лежит в workdir.
- [ ] Каждый валидный результат → UPDATE статус (не удалять — вести траекторию).
- [ ] **TZ-гейт**: при чтении не-цены таблиц сверить `max(bt)` попарно с фактическим запросом.
- [ ] **Репликация-гейт расширений**: при форке проверенного скрипта СНАЧАЛО воспроизвести reference-прогон и сверить headline-цифры 1:1; расхождение = баг механики форка (сдвиг сигнала на бар, неверный TZ), НЕ изменение рынка.
- [ ] **Anti-reincarnation**: |corr| новой фичи с любой мёртвой >0.7 при n≥30 ⇒ REJECT без бэктеста.
- [ ] Гейт-блок спеки обязан требовать печать: n, net/WR, t **по каждой стороне** (long/short отдельно), по годам, доля символов с положительным средним, IS и OOS отдельно + чувствительность к издержкам (цена стопа на 0.02–0.05% хуже уровня заливки). Гейт без разбивки по сторонам пропускает пул, собранный одной стороной.

## Ключевые цифры для сравнения (что дальше)
- COT extreme (|z|≥2.0) на IS: WR, ROI, MDM по справедливости (CC-MDD, а не M1-MDD).
- COT extreme на OOS: то же.
- Ratio IS/OOS: если IS/OOS ratio > 2 — переоптимизация на режим, не устойчивый edge.
- Если IS>0 и OOS<0 — режим-артефакт, отпадает.

## Связанные файлы
- `scripts/gen_hypothesis_task.py` — генерация канбан-задач для каждого выявленного кандидата.
- `references/death-patterns.md` — каталог смерти (проверка по годам, пустым ячейкам, режиму-артефактам).
- `references/axis-explosion-template.md` — осевая развёртка гипотез.
- `research/cot-fx-strategy/notes.md` — рабочие заметки (Step 0 — маппинг тикеров).
