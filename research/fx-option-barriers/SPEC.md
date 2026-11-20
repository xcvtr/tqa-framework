---
name: fx-option-barriers
description: "FX option barriers - two paths: (A) round-number key-level proxy on forex.bars, (B) forward OTC dealer barrier collection"
status: pre-registration (до прогона)
date: 2026-11-21
source: forex.bars (CH); forward OTC expiry lists (live collection)
trigger: "Use when researching FX option barriers - key levels proxy or OTC barrier collection."
---

# FX Option Barriers — Pre-registration Spec

## Step 0 — Data Mapping
- **Path A (круглые уровни, proxy)**: forex.bars (CH, 2019-2026, 8 pairs + XAU). Проверяемо СЕЙЧАС.
  - Роль: психологические/дилерские key levels как прокси OTC гамма-barriers
- **Path B (OTC-барьеры вперёд)**: нет исторического фида → НЕ бэктест; ежедневная коллекция дилерских expiry-списков (Forexlive/любые открытые) 6-12 мес, потом live-торговля «известный барьер сегодня». Данные только вперёд (live), не backtest.
- Confirm: FX-опционы OTC; DTCC/Investing/GitHub не дают исторического календаря. Step 0 verdict: Path A проверяем, Path B накопительный.

## Path A — Round-number key level hypothesis
- **Механизм**: у круглых уровней (EURUSD 1.1000/1.1500; JPY 105.00; XAU 4400/4500...) ОТС gamma концентрируется. Дилеры хеджируют → цена «залипает» (pinning) или резко пробивает at expiry.
- **Сигнал**: touch круглого уровня → направленный forward-return (отбой/продолжение), условный на до-сигнальной динамике
- **Горизонт**: 1-6 дней (expiry-tail effect)
- **Режим (ex-ante)**: до-сигнальная инерция (тренд/флэт), направление к/от уровня
- **Pre-screen**: touch level → forward-return доля>50% и стабильна по годам vs baseline (touch не-круглого уровня). |led| порог.
- **Дефляция**: split по годам (2019-2026), по паре, Бонферрони по N ситуаций, baseline обязателен.

## Path B — Forward OTC collection (live)
- Механизм: забирать ежедневные OTC FX expiry (strike+notional по валютам) с открытых публичных источников, копить ≥6-12 мес, торговать «известный сегодня барьер».
- НЕ бэктест. Это накопление данных вперёд + live-эксперимент.
- Ресурс: система cron / выгрузка; хранить в CH (schema fxobar).

## Gates / Protocol
- Path A: полный протокол falsification (ex-ante [:i], дефляция по годам+паре, baseline, кластеризация ~10д, комиссия/spread, репликация 1:1).
- Path B: живой, отчёт по знаку коллектора, деградация источника — стоп.

## Комиссия/издержки (FX)
- Spread AlfaForex per pair (measured, not fixed). move должен быть 3-5× spread/sdealку.
- 0.05% round-trip fallback MOEX-канон НЕ годится для FX — spread measured per symbol.

## Проверка готовности
- [ ] Path A: prvë prescreen на bars.
- [ ] Path B: коллектор → где хранить (CH fxobar), срок накопления.
- [ ] Вердикт в каталог смерти (death-patterns.md) если мёртв.
