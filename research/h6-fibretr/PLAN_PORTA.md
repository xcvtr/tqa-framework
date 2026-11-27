# H6-fibretr → tqa-f: статус порта (обновлено 2026-11-23)

## Research-этап: LIVE_EDGE (закрыт)
- X=70% отката, entry=both, L=5, rat>=4: mean +25.39 пп, t=4.42>3.72, cross 9/9,
  OOS +56.76 пп, baseline −6.56 пп мёртв. Файлы: `research/h6-fibretr/`.

## ВАЖНО: система времени (установлено при порте)
- Эталон H6 считался на parquet из `/home/user/tmp/h4_impulse/data/*.parquet`,
  метки времени = CH_true_utc + 3ч, плюс эталонный CUTOVER-сдвиг +2ч (до 2026-08-10).
  Т.е. эталон жил в своей TZ (≈UTC+5), сессии/выходы — по ней.
- Порт обязан работать в каноне tqa-f: **CH forex.bars через data_provider
  (истинный UTC, seam 2026-08-10 уже применён), сессии 0–8/8–13/13–22 UTC**.
- Поэтому бай-в-бай паритет невозможен/не нужен; паритет — качественный
  (та же механика → тот же класс результата).

## Порт в tqa-f (ГОТОВО, паритет PASS)
Файлы:
- `strategies/fibretr/detect.py` — каузальный детектор: ATR=SMA(TR,14) M1,
  move=|close[t]−open[t−L+1]|, импульс move/ATR≥rat, лучший L∈2..5 на бар,
  ВСЕ события (без топ-1 на сессию — в эталоне его нет!),
  уровни лимитки X% / пробоя, session_end. API: detect(), check_fill(), atr_series().
- `scripts/fibretr_backtest.py` — автономный бэктест по CH (не через run_days:
  фибретру не подходит общий trend_sma-клок с входом на первом 5м-баре дня).
  CLI: --start/--end/--tickers/--X/--entry/--L/--rat/--atr_n.
  Считает full/train(≤2023)/OOS(≥2024)/baseline/by_year/by_pair.
- `scripts/fibretr_parity.py` — сравнение порта с эталоном H6 (качественное),
  пишет PASS/FAIL в results/fibretr_parity_*.txt.

Результаты (results/fibretr_*.csv/json/log):
- full: n=504468, mean +19.29 пп, t=10.05, WR 53.8%, cross 9/9, net_pct +880%
- baseline: n=504989, mean −2.47 пп, t=−1.88, cross 0/9 (мёртв)
- train: n=350488, mean +10.26, t=8.18, cross 9/9
- OOS: n=153980, mean +39.84, t=7.16, cross 9/9
- по годам: 2019–2026 все положительные; по парам: 9/9 (xauusd +207 пп/сделку)
- pytest: 31/31 PASS (движок/детектор не сломаны)

## Что откатил от делегата (ernie-5.5)
- engine.py: убрана сломанная ветка fibretr (вклинивал в trend_sma ENTRY-блок,
  lambda с 2 аргументами, вход на первом 5м-баре дня — концептуально неверно;
  делегат доложил «всё готово» при 0 сделках в summary).
- detect.py: топ-1 на сессию убран (в эталоне его нет) → все импульсы.
- fibretr_backtest.py / fibretr_parity.py переписаны полностью.
- Мусор делегата (пустые fibretr_summary_2024*.json, trades 1 байт) — НЕ удалён
  (по правилу: без согласования не удалять; можно почистить после ОК).

## LIVE-этап (следующий, после подтверждения)
- detector_cli scan --strategy fibretr (детектор уже готов; надо связать
  с scripts/detector_cli.py как 'ir').
- position_cli --mode paper + rolling-паритет live↔bt (generate_candidates
  на каждый live-момент).
- Сайзинг/риск: xauusd даёт ~207 пп/сделку и, вероятно, большую часть MDD
  (в H6 ~88%) — решить размер позы/лимит по паре до папера.

## ⚠️ 2026-11-24: пересмотр издержек (после вопроса «xau спеку проверь»)
- Спека AlfaForex актуальна (скилл update_forex_specs, обновлена 20.11.2026):
  xau = contract 100oz, point 0.01, **спред 45 пп**, комиссия 0, маржа 2.5%.
- Баг порта: издержки считались **H6-комиссией round-trip** (xau 35 пп, валюты
  1.0/0.6/2.0 пп), правильная стоимость = **спред AlfaForex в пунктах** (xau 45,
  eurusd 1.4, gbpusd 2.1, usdjpy 2.0, ...) — комиссия 0.
- Честный пересчёт базы (9 пар, из CSV): mean 19.29→**17.70 пп**, итог −8%,
  WR 53.8→52.2%, **cross 9/9 остаётся**. Сигнал жив, ROI ниже.
- Баг трейлинга в research/ampl_vect.py: np.argmax(hit) брал пик ВСЕЙ сессии
  (mean $46k/сделку xau — нереально) вместо первого бара касания стопа.
  Пересчёт — research/h6-fibretr/ampl_final.py (делегировано 2026-11-24).
