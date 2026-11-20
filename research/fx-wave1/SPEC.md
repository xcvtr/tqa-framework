---
name: fx-wave1
description: "FX wave-1 hypothesis set - 3 orthogonal axes tested on kanban: H1 vol-regime gate, H2 news-direction, H3 session x DOM-regime"
status: pre-registration (до прогона)
date: 2026-11-21
source: forex.bars (CH), forex.dom_clean (CH), fxstreet economic calendar
trigger: "Use before running FX hypothesis tasks on kanban."
---

# FX Wave-1 — Pre-registration Spec

## Step 0 — Data
- forex.bars (CH 10.0.0.60/64:8123): M1 OHLC 2019-2026, pairs eurusd gbpusd usdjpy usdchf usdcad audusd xauusd
- forex.dom_clean (CH): DOM cluster snapshots per pair
- Spreads: AlfaForex measured per pair (point-level, half in/out), NOT fixed 0.05%
- move must exceed 3-5x spread per trade

## TZ-канон
- forex.bars: история 2019->2026-08-09 = истинный UTC -2h; live с 2026-08-10 = истинный UTC. Выравнивание
  ТОЛЬКО через tqa_framework.utils.forex_tz (forex_utc_sql/forex_window_sql/clean_frame). НЕ toTimeZone.
- DOM dom_clean: истинный UTC без сдвига.
- daily-агрегация для pre-screen достаточна (нет внутридневного TZ-чувства).

## Гипотезы
H1 (vol-regime gate): edge momentum/reversion условно на бакете реализованной волатильности + betсайзинг 1/sigma.
H2 (news-direction): направленные движения в окне ±3д вокруг плановых макро (FOMC/CPI/NFP via calendar) 
    устойчиво предсказываются / или волатильность отличается.
H3 (session x DOM-regime): edge профиля сессии (Asia/Eur/US) x DOM-кластер-режим (скопление толпы).

## Gates / Protocol (одинаков для всех)
1. PRE-SCREEN ≤2 мин без модели: корр сигнала ↔ forward-return, |corr|≤0.03 нестабилен → СТОП.
2. Режим ex-ante [:i]. Дефляция: сплит режима + кросс-тикер + walk-forward + Бонферрони по N + по-годам.
3. Baseline обязателен (наивный тот же ценовой механизм без фичи). Фильтр-прокси отсекать.
4. Кластеризация ~10д=1 эпизод, t по кластерам.
5. Комиссия: measured spread per pair. 0.05% fallback НЕ годится (FX intraday).
6. Репликация 1:1 независимым скриптом.
7. Ортогональность: |corr|>0.7 с мёртвым (COT, canal, momentum-перефит) = отклонить.
