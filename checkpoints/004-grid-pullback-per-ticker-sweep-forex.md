---
title: "grid-pullback v3: per-ticker свип 140 AlfaForex + свип параметров causal"
checkpoint: 004
date: 2026-11-28
tags: [checkpoint, tqa-f, grid-pullback, per-ticker, forex, roi-capital]
---

# Per-ticker свип 140 тикеров AlfaForex (grid-v3 causal)

## Что сделано
Прогнал grid-v3 (каузальный детект) по 140 тикерам AlfaForex, каждый — своим лучшим конфигом из свипа, MTM каноном. Добавил свопы в MTM (оказались = 0 для скальпа). Оформил результат понятно: ROI от капитала, группировка по рынкам.

## Методика (`per_ticker_sweep.py 3.0 0.01`)
- Данные напрямую `load_ticker_bars(2024..2027)` из CH `forex.bars` (НЕ `load_bars` — тот резал на 2026-01-01).
- MTM досл��вно из `grid_v3_causal_sl_mtm.py`: thr=3, стоп≥5×спред, фикс. размер RISK=1%, полное ГО (плечо 40), M1 MTM.
- Конфиг: на каждый символ — cfg из сетки с лучшим median/сделку IS 2025.
- Колонки CSV: `n25/r25/dd25` (IS 2025) / `n26/r26/dd26` (OOS 2026). **r25/r26 = ROI от капитала** (возврат по equity-кривой MTM), **dd = maxDD капитала по M1**.

## Результаты
- 140 тикеров: OK 127, NOCFG 13 (`*dkk,akrn,moex,coin,mstr,brkb,magn,ibit,plzl,tcsg,xagusd,imoex,dxy,dax`).
- OOS>0 = 118, OOS≤0 = 9 (sngs −2.4%, usdcny, usdsgd, moex, mcd, jnj, cost, ftse, audnzd). Медиана OOS +22.4%.

### Место форекса (медианный OOS ROI от капитала)
| рынок | тикеров | OOS ROI (мед.) | прим. |
|---|---|---|---|
| forex | 40 | **+51%** (92% приб.) | единый конфиг lim10\|only2\|2.0\|0.5, IS→OOS 0.71 |
| энергетика | 3 | +128% | 2-3 тикера = шум |
| крипто | 2 | +165% | 2 тикера = шум |
| us_stock | 44 | +19% | |
| ru_stock | 28 | +17% | |
| индекс | 6 | +4.7% | |
| металлы | 3 | +2% | |

Форекс топ OOS: tryrub +134%, eurtry +102%, cnyrub +101%, usdtry +99%, usdjpy +96%, usdcad +92%, eurusd +82%, eurjpy +82%, usdzar +81%, usdchf +79%. maxDD форекса ≤6.4%.

**Вывод:** Форекс — лидер по возврат×надёжность (массовая выборка 40 тикеров, ~100-300 сделок/год, стабильный IS→OOS, маленькие DD, единый конфиг). Крипто/энерго выше номинально, но выборка 2-3 — не переносить в прод.

## Свопы
Добавлены в MTM (swap_l/swap_s из ALFA_parsed, в пунктах → % номинала за ночь, начисление при пересечении полуночи для открытой позиции). **Результат = 0:** скальп (maxDD-сделки до суток) закрывает позиции до ролловера, ни одного переноса через полночь → своп не влияет. Цифры со свопом = без свопа.

## Свип параметров ��од causal (отдельно)
Оптимум **satr=1.0/depth=0.382** (IS med +0.141/OOS +0.111), но стабильнее **satr=2.0** (0.114→0.114). Для прод: satr=2.0 (консервативный канон), 1.0 — если агрессивнее.

## Файлы
- `research/grid-pullback/per_ticker_sweep.py` — свип (268 строк, исправлен: cset vs cfg, канон get_spread_pct, load_ticker_bars, свопы)
- `research/grid-pullback/per_ticker_results.csv` — 140 строк (НЕ коммитится, .gitignore? — добавить маску)
- `research/grid-pullback/notes.md` — отчёт (ROI от капитала, группировка по рынкам)
- `research/grid-pullback/v3_notes.md` — вердикт v3 (promoted-candidate при move_local≥3×ATR)

## Состояние для продолжения
- Кирпич grid-pullback: v3 = promoted-candidate с фильтром move_local≥3×ATR, satr=2.0. Ответ: форекс переносимый, остальное шум.
- Запуск свипа: `cd research/grid-pullback && python3 per_ticker_sweep.py 3.0 0.01`
- Коммит: после этого файла (git push).
