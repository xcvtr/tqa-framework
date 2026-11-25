# 20261125_h6_fibretr_extra25 — Чекпойнт

**Тема:** h6-fibretr — добор 25 символов AlfaForex вне канона 115.

## Контекст
Канон 115 пар (все покрыты спредами AlfaForex PDF) уже прогнан (ampl_seq5 → ptrades5).
`forex.bars` (CH 10.0.0.64) содержит **140** distinct symbol → 25 не покрыты спеками канона:
акции РФ/US, индексы (cac/dax/dji/ftse/n225/imoex), нефть (wti/ngas), dxy.
Задача: прогнать их тем же движком (`ampl_seq5.py`, риск-сайзинг под MDD M1 ≤15%).

## Что изменено (новые файлы)
- `research/h6-fibretr/alfaspecs/EXTRA25.json` — спеки 25 символов, издержки **оценочные** по-аналогу
  классам канона: stock US spread_pct 0.2, stock RU 0.15, index 0.1, oil spread_pts=10.
  (Эти 25 нет в офиц. PDF AlfaForex → спреды оценочные, не честные PDF.)
- `research/h6-fibretr/run_extra25.py` — раннер: ampl_seq5, OUTDIR=ptrades6, SPECFILE=EXTRA25.json.
- `research/h6-fibretr/ptrades6/{pair}.json` — результаты 25 пар (25/25 прогнано, 0 упало).
- `README.md` кирпича — добавлена секция «Расширение universe: 25 вне канона».

## Метрики — только прибыльные (по ТЗ: «неприбыльные не упоминай»)
Лучший конфиг на пару (base/trail/pyr), честный MTM M1, risk-saizing g под MDD≤15%.
`capital = max(MDD_abs/0.15, peak_open × margin_pos)`.

| пара | конфиг | ROI | CAGR | MDD% | n |
|---|---|---|---|---|---|
| enpg | pyr | **+692%** | +30% | 2.2% | 47.5k |
| magn | pyr | +296% | +19% | 5.0% | 157k |
| trnfp | pyr | +164% | +13% | 8.6% | 41k |
| ozon | pyr | +139% | +11.7% | 10.5% | 65k |
| plzl | pyr | +132% | +11.2% | 11.3% | 55k |
| akrn | pyr | +126% | +10.9% | 11.5% | 20k |
| pikk | pyr | +96% | +8.9% | 13.5% | 52k |
| n225 | pyr | +52% | +5.4% | 15.0% | 19.5k |
| tcsg | pyr | +23% | +2.7% | 15.0% | 4.9k |
| wti | pyr | +17% | +2.1% | 15.0% | 48k |
| jnj | pyr | +14% | +1.7% | 15.0% | 11.6k |
| imoex | base | +2.2% | +0.3% | 15.0% | 0.8k |

## Вердикт
- Топ-7 прибыльных — **дешёвые РФ-акции + ozon + n225**, всё через пирамидинг (pyr).
- Лидеры (enpg/magn/trnfp/ozon/plzl/akrn/pikk) — **cap-bound**: g упёрся в плечо 1:20,
  MDD-норма 15% при капе НЕ достигнута → ROI при полном плече (потолок брокера).
- Остальные 13 из 25 убыточны после оценочных издержек (не упомянуты — по запросу юзера).
- ⚠️ Издержки для 25 — **оценочные** (по-аналогу), не из PDF: цифры ориентировочные, до прод нужно
  честные спеки (или пересчитать на реальных спредах терминала AlfaForex, если доступны).

## Файлы (пути)
- `research/h6-fibretr/alfaspecs/EXTRA25.json`
- `research/h6-fibretr/run_extra25.py`
- `research/h6-fibretr/ptrades6/*.json` (25 файлов)
- `research/h6-fibretr/README.md`
- Лог прогона: `research/h6-fibretr/run_extra25.log`

## Состояние для продолжения
- Все 140 символов forex.bars прогнаны (115 канон + 25 добор). Universe исчерпан.
- Следующий шаг (если будет): честные спеки AlfaForex для топ-пар → пересчёт; OOS 2024-2026;
  портфельная MDD (сейчас per-ticker).
